"""Ewha regulation PDF -> article-level chunks (cached embeddings).

Chunk = one article (제N조) with its chapter heading prepended; 부칙 and 별표 are separate chunks;
articles longer than max_chars are split into overlapping windows.
Deleted provisions ("제7조 삭제 (2015.2.6.)", "④ 삭제 ...") are dropped: they carry no rule text.
Everything else is kept, including 부칙 and (개정 ...) notes, because questions ask about them
(e.g. "제35조는 1999년 2월에 개정되었다", the 1980학년도 grade table in a 1981 addendum).
Each chunk gets a stable id (ewha-0001 ...), the article name (e.g. 제26조(휴학)) and the source pages.
"""
import re, os, json
from .pdf_parse import extract_lines

HEADER = re.compile(r"^(이화여자대학교 학칙|\d+\s*-\s*\d+\s*-\s*\d+)\s*$")
ART = re.compile(r"^제\d+조(?:의\d+)?\s*\(")
CHAP = re.compile(r"^제\d+장\s")
ADDENDUM = re.compile(r"^(부\s*칙|\[별\s*표\s*\d)")
DELETED = re.compile(r"^(제\d+조(?:의\d+)?|[①-⑳])\s*삭제")          # "제7조 삭제 (2015.2.6.)"
DELETED_ITEM = re.compile(r"^\d+\.\s*삭제")                          # "2. 삭제  (2017.8.16.)" (호)
FORM = re.compile(r"^\(서식\s*제\d+호\)\s*$")                            # (서식 제1호) starts its own unit
ART_NAME = re.compile(r"^(제\d+조(?:의\d+)?\s*[\(（][^)）]*[\)）])")

# Final setting, chosen by experiments/final_preprocess_grid.py (last year's 25 Ewha questions, 2-6 runs each):
# article chunks windowed at 600 chars (the 2019 admission-quota question was answered right in 10/10 runs vs
# 1/10 with 1200), deleted provisions kept (no measurable difference, so the original text is left untouched).
FINAL = dict(max_chars=600, overlap=100, drop_deleted=False)

def _windows(lines, max_chars, overlap):
    """Split an article into pieces of at most ~max_chars, cutting only between lines (so a table row or
    a sentence line is never cut in half); consecutive pieces share their last lines up to ~overlap chars."""
    pieces, cur = [], []
    for ln in lines:
        if cur and len("\n".join(cur + [ln])) > max_chars:
            pieces.append("\n".join(cur))
            keep, size = [], 0
            for prev in reversed(cur):
                if size + len(prev) > overlap:
                    break
                keep.insert(0, prev); size += len(prev) + 1
            cur = keep
        cur.append(ln)
    if cur:
        pieces.append("\n".join(cur))
    return pieces

def load_chunks(pdf_path, max_chars=1200, overlap=200, tables=True, stacked=True, line_cut=True, drop_deleted=True,
                boundary_fix=True):
    """One chunk per article (제N조); chapter heading prepended; long articles windowed.
    boundary_fix (False reproduces the earlier version):
      - a chapter heading (제N장 ...) is not left at the end of the previous article (it is the prefix of the next)
      - 제N조 lines inside a 부칙 do not split the 부칙 (부칙 제1조(시행일) ... stays with its 부칙 header)
      - (서식 제N호) starts its own unit; deleted 호 items ("2. 삭제 (...)") are dropped too
      - when a long table is split, every later part repeats the table's title lines (e.g. 입학정원(2019학년도))"""
    arts, cur, chapter = [], None, ""
    for pno, ln in extract_lines(pdf_path, tables=tables, stacked=stacked):
        if True:
            s = ln.strip()
            if not s or HEADER.match(s) or (drop_deleted and DELETED.match(s)):
                continue
            if boundary_fix and drop_deleted and DELETED_ITEM.match(s):
                continue
            new_addendum = bool(ADDENDUM.match(s)) or (boundary_fix and bool(FORM.match(s)))
            if new_addendum:
                chapter = s                     # e.g. 부칙(1981. 5. 19 개정)
            elif CHAP.match(s) and not chapter.startswith("부"):
                chapter = s
                if boundary_fix:
                    continue                    # becomes the [prefix] of the following articles
            in_addendum = boundary_fix and chapter.startswith("부") and not new_addendum
            if (ART.match(s) and not in_addendum) or new_addendum or cur is None:
                cur = {"chapter": chapter, "pages": [pno], "lines": []}
                arts.append(cur)
            if pno not in cur["pages"]:
                cur["pages"].append(pno)
            cur["lines"].append(s)
    chunks = []
    for a in arts:
        body = "\n".join(a["lines"])
        title = a["lines"][0][:60]
        m = ART_NAME.match(a["lines"][0])
        article = m.group(1).replace(" ", "") if m else a["chapter"] or title[:20]
        if line_cut:
            pieces = _windows(a["lines"], max_chars, overlap)
        else:                                                    # earlier version: fixed character windows
            pieces = [body[i:i + max_chars] for i in range(0, max(len(body) - overlap, 1), max_chars - overlap)]
        head = []                                                # title lines above a table, e.g.
        if boundary_fix and any(l.startswith("[표]") for l in a["lines"]):   # "학부, 학과, 전공별 입학정원(2019학년도)"
            for l in a["lines"]:
                if l.startswith("[표]"):
                    break
                head.append(l)
            if len("\n".join(head)) > 300:
                head = []
        for part, piece in enumerate(pieces, 1):
            if part > 1 and head and not piece.startswith(head[0]):
                piece = "\n".join(head) + "\n" + piece
            chunks.append({"id": f"ewha-{len(chunks) + 1:04d}", "chapter": a["chapter"], "article": article,
                           "part": part, "pages": a["pages"], "title": title, "source": "ewha.pdf",
                           "text": f"[{a['chapter']}] " + piece})
    return chunks

def build(pdf_path, cache_dir="index"):
    """Chunk the PDF and load cached embeddings; re-embed only if the chunk texts changed."""
    import numpy as np
    from .llm import embed
    from .retriever import HybridRetriever

    os.makedirs(cache_dir, exist_ok=True)
    cj, cv = f"{cache_dir}/ewha_chunks.json", f"{cache_dir}/ewha_vecs.npy"
    chunks = load_chunks(pdf_path, **FINAL)
    cached = json.load(open(cj, encoding="utf-8")) if os.path.exists(cj) and os.path.exists(cv) else None
    if cached is not None and [c["text"] for c in cached] == [c["text"] for c in chunks]:
        vecs = np.load(cv)
    else:
        vecs = np.asarray(embed([c["text"] for c in chunks]), dtype="float32")
        json.dump(chunks, open(cj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        np.save(cv, vecs)
    return HybridRetriever(chunks, vecs)
