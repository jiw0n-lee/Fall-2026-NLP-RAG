"""Collect introductory Wikipedia articles and extend the team hybrid index."""
import argparse
import hashlib
import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import build_indexes as builder

API = "https://en.wikipedia.org/w/api.php"
TOPICS = {
    "Law": ("Criminal law", "Tort", "Criminal defenses", "Evidence (law)",
            "Comparative law", "International law"),
    "Psychology": ("Abnormal psychology", "Cognitive psychology", "Social psychology",
                    "Developmental psychopathology", "Personality psychology", "Moral development"),
    "Business": ("Marketing", "Environmental economics", "Corporate social responsibility",
                 "Financial accounting", "Management accounting", "Partnership"),
    "Philosophy": ("Consequentialism", "Deontology", "Virtue ethics", "Applied ethics",
                   "Political philosophy", "Philosophy of mind"),
    "History": ("Historiography", "World history", "Human evolution", "Paleoanthropology",
                "History of Europe", "Industrial Revolution"),
}
BACK_MATTER = re.compile(
    r"^\s*=+\s*(?:See also|References|Works cited|Sources|Bibliography|Further reading|External links)\s*=+\s*$",
    re.IGNORECASE | re.MULTILINE,
)
MAX_CHARS = 12000


def fetch(title, contact, archive):
    params = urlencode({
        "action": "query", "prop": "extracts|info", "explaintext": 1,
        "exlimit": 1, "inprop": "url", "redirects": 1,
        "titles": title, "format": "json", "formatversion": 2, "maxlag": 5,
    })
    url = f"{API}?{params}"
    digest = hashlib.sha256(url.encode()).hexdigest()[:16]
    raw_path = archive / f"{digest}.json"
    meta_path = archive / f"{digest}.source.json"
    if raw_path.exists() and meta_path.exists():
        return json.loads(raw_path.read_bytes()), json.loads(meta_path.read_text())
    request = Request(url, headers={
        "User-Agent": f"Fall2026NlpRag/1.0 ({contact})",
        "Accept": "application/json",
    })
    for attempt in range(4):
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read()
            parsed = json.loads(raw)
            if parsed.get("error", {}).get("code") == "maxlag":
                time.sleep(5 * (attempt + 1))
                continue
            if "error" in parsed:
                raise RuntimeError(f"Wikipedia API: {parsed['error']['code']} for {title}")
            break
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise RuntimeError(f"Wikipedia HTTP {error.code} for {title}") from None
            time.sleep(2 ** (attempt + 1))
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2 ** (attempt + 1))
    else:
        raise RuntimeError(f"Wikipedia maxlag persisted for {title}")
    meta = {
        "requested_title": title, "api_url": url, "raw_file": raw_path.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
    raw_path.write_bytes(raw)
    builder.write_json(meta_path, meta)
    time.sleep(0.15)
    return parsed, meta


def collect(archive, contact, existing_pages, documents_path):
    archive.mkdir(parents=True, exist_ok=True)
    documents, manifest = [], []
    seen = set(existing_pages)
    for domain, titles in TOPICS.items():
        for title in titles:
            parsed, meta = fetch(title, contact, archive)
            page, = parsed["query"]["pages"]
            if page.get("missing") or not page.get("extract"):
                manifest.append({**meta, "domain": domain, "included": False, "reason": "missing_extract"})
                continue
            page_id = page["pageid"]
            if page_id in seen:
                manifest.append({**meta, "domain": domain, "included": False, "reason": "duplicate_page",
                                 "page_id": page_id})
                continue
            seen.add(page_id)
            text = BACK_MATTER.split(page["extract"], maxsplit=1)[0].strip()
            if len(text) > MAX_CHARS:
                boundary = text.rfind("\n", MAX_CHARS * 3 // 4, MAX_CHARS)
                text = text[:boundary if boundary >= 0 else MAX_CHARS].strip()
            if len(text) < 100:
                manifest.append({**meta, "domain": domain, "included": False, "reason": "short_extract"})
                continue
            url = f"https://en.wikipedia.org/w/index.php?oldid={page['lastrevid']}"
            documents.append({
                "page_id": page_id, "title": page["title"], "text": text, "domain": domain,
                "url": url, "retrieved_at": meta["retrieved_at"],
            })
            manifest.append({**meta, "domain": domain, "included": True,
                             "page_id": page_id, "title": page["title"], "revision_url": url})
            print(f"Collected {len(documents)}: {page['title']}", flush=True)
    builder.write_json(archive / "manifest.json", manifest)
    with documents_path.open("w", encoding="utf-8") as file:
        for doc in documents:
            file.write(json.dumps(doc, ensure_ascii=False) + "\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build(base, output, documents_path, key):
    import faiss

    with (base / "chunks.jsonl").open(encoding="utf-8") as file:
        existing = [json.loads(line) for line in file]
    existing_ids = [chunk["chunk_id"] for chunk in existing]
    base_meta = read_json(base / "faiss_metadata.json")
    base_index = faiss.read_index(str(base / "wiki.faiss"))
    if (base_meta["row_to_chunk_id"] != existing_ids or base_index.ntotal != len(existing_ids)
            or base_meta["passage_model"] != builder.PASSAGE_MODEL
            or base_meta["query_model"] != builder.QUERY_MODEL
            or base_index.metric_type != faiss.METRIC_INNER_PRODUCT):
        raise ValueError("The existing FAISS index or metadata does not match the base chunks.")
    new = builder.load_chunks(documents_path)
    if set(existing_ids) & {chunk["chunk_id"] for chunk in new}:
        raise ValueError("A new chunk duplicates an existing chunk ID.")
    combined = existing + new
    output.parent.mkdir(parents=True, exist_ok=True)
    cache = output.parent / ".wiki_embedding_cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "index"
        staging.mkdir()
        builder.build_faiss(new, staging, cache, key)
        new_index = faiss.read_index(str(staging / "wiki.faiss"))
        base_index.merge_from(new_index)
        faiss.write_index(base_index, str(staging / "wiki.faiss"))
        with (staging / "chunks.jsonl").open("w", encoding="utf-8") as file:
            for chunk in combined:
                file.write(json.dumps(chunk, ensure_ascii=False) + "\n")
        builder.write_json(staging / "bm25_index.json", builder.build_bm25(combined))
        builder.write_json(staging / "faiss_metadata.json", {
            **base_meta, "row_to_chunk_id": [c["chunk_id"] for c in combined],
        })
        staging.rename(output)
    return len(existing), len(new), len({c["page_id"] for c in new})


def main():
    parent = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-index-dir", type=Path, default=parent / "full_build")
    parser.add_argument("--output-dir", type=Path, default=parent / "expanded_build")
    parser.add_argument("--archive", type=Path, default=parent / "coverage_sources")
    parser.add_argument("--contact", default="https://github.com/jiw0n-lee/Fall-2026-NLP-RAG")
    parser.add_argument("--use-archive", action="store_true", help="Build from an existing collected snapshot")
    args = parser.parse_args()
    if args.output_dir.exists():
        parser.error("Use a new output directory.")
    key = os.environ.get("UPSTAGE_API_KEY")
    if not key:
        parser.error("Set UPSTAGE_API_KEY.")
    documents_path = args.archive / "documents.jsonl"
    if not args.use_archive:
        with (args.base_index_dir / "chunks.jsonl").open(encoding="utf-8") as file:
            existing_pages = {json.loads(line)["page_id"] for line in file}
        collect(args.archive, args.contact, existing_pages, documents_path)
    old, added, articles = build(args.base_index_dir, args.output_dir, documents_path, key)
    print(f"{old} original + {added} new passages from {articles} additional pages", flush=True)


if __name__ == "__main__":
    main()
