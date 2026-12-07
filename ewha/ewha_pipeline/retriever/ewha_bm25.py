"""Rank shared Ewha regulation chunks with BM25 for RRF integration."""

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import re
import unicodedata


ARTICLE_PATTERN = r"제\s*[0-9]+\s*조(?:\s*의\s*[0-9]+)?"
TOKEN_PATTERN = re.compile(rf"(?P<article>{ARTICLE_PATTERN})|[가-힣]+|[a-z0-9]+")
CHUNK_HEADER = re.compile(
    r"^=== (?P<chunk_id>ewha-[0-9]+) \| (?P<title>.+) \| part (?P<part>[0-9]+)"
    r" \| p\.(?P<first_page>[0-9]+)(?:-(?P<last_page>[0-9]+))? ===[ \t]*$"
)
QUESTION_LABEL = re.compile(r"^QUESTION\s*([0-9]+)\s*\)", re.IGNORECASE)


def tokenize(text):
    """Keep word tokens, Hangul bigrams, and normalized article numbers."""
    text = unicodedata.normalize("NFKC", text).casefold()
    tokens = []
    for match in TOKEN_PATTERN.finditer(text):
        word = match.group()
        if match.lastgroup == "article":
            tokens.append("article:" + re.sub(r"\s+", "", word))
            continue
        tokens.append("word:" + word)
        if "가" <= word[0] <= "힣":
            tokens.extend("bigram:" + word[i:i + 2] for i in range(len(word) - 1))
    return tokens


def load_chunks(path):
    """Parse support's ewha.txt while preserving the shared ID and body."""
    lines = Path(path).read_text(encoding="utf-8-sig").split("\n")
    headers = []
    for position, line in enumerate(lines):
        if line.startswith("=== ewha-"):
            match = CHUNK_HEADER.fullmatch(line)
            if match is None:
                raise ValueError(f"Invalid chunk header at line {position + 1}")
            headers.append((position, match))
    if not headers or any(line.strip() for line in lines[:headers[0][0]]):
        raise ValueError("Expected shared ewha.txt chunk headers")

    chunks = []
    end_positions = [position for position, _ in headers[1:]] + [len(lines)]
    for (position, header), end in zip(headers, end_positions):
        first_page = int(header["first_page"])
        last_page = int(header["last_page"] or header["first_page"])
        chunks.append({
            "chunk_id": header["chunk_id"],
            "title": header["title"],
            "part": int(header["part"]),
            "pdf_pages": list(range(first_page, last_page + 1)),
            "text": "\n".join(lines[position + 1:end]).strip("\n"),
        })
    return chunks


class BM25Index:
    """Build once from the team's chunks and reuse for multiple questions."""

    def __init__(self, chunks, *, tokenizer=tokenize):
        self._tokenizer = tokenizer
        self._chunk_ids = []
        lengths = []
        seen_ids = set()
        postings = defaultdict(list)
        for position, record in enumerate(chunks):
            chunk_id = record.get("chunk_id")
            if not isinstance(chunk_id, str) or not chunk_id.strip():
                raise ValueError(f"Chunk {position + 1} is missing a valid shared ID")
            if chunk_id in seen_ids:
                raise ValueError(f"Duplicate shared chunk ID: {chunk_id!r}")
            body = record.get("text")
            if not isinstance(body, str) or not body.strip():
                raise ValueError(f"Chunk {chunk_id!r} has no searchable body text")
            title = record.get("title", "")
            first_line = body.split("\n", 1)[0]
            indexed_text = body
            if "".join(title.split()) not in "".join(first_line.split()):
                indexed_text = f"{title}\n{body}"
            terms = tokenizer(indexed_text)
            for term, frequency in Counter(terms).items():
                postings[term].append((position, frequency))
            lengths.append(len(terms))
            self._chunk_ids.append(chunk_id)
            seen_ids.add(chunk_id)

        document_count = len(lengths)
        total_length = sum(lengths)
        if total_length == 0:
            raise ValueError("The shared chunk corpus contains no searchable tokens")

        average_length = total_length / document_count
        k1, b = 1.2, 0.75
        self._length_norm = [k1 * (1 - b + b * length / average_length) for length in lengths]
        self._postings = postings
        self._term_weights = {
            term: (k1 + 1) * math.log1p((document_count - len(entries) + 0.5) / (len(entries) + 0.5))
            for term, entries in postings.items()
        }

    def search_bm25(self, query, top_k=10):
        """Return shared chunk IDs, 1-based ranks, and BM25 scores."""
        if type(top_k) is not int or top_k < 0:
            raise ValueError("top_k must be a non-negative integer")
        if top_k == 0:
            return []

        scores = defaultdict(float)
        for term in dict.fromkeys(self._tokenizer(query)):
            if term in self._postings:
                weight = self._term_weights[term]
                for position, frequency in self._postings[term]:
                    scores[position] += weight * frequency / (frequency + self._length_norm[position])

        positions = sorted(scores, key=lambda position: (-scores[position], position))[:top_k]
        return [
            {"chunk_id": self._chunk_ids[position], "rank": rank, "score": scores[position]}
            for rank, position in enumerate(positions, start=1)
        ]


def search_ewha_samples(index, questions_path, top_k=10):
    """Return candidate rankings for the 12 Ewha questions in test_samples.csv."""
    results = {}
    with Path(questions_path).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            prompt = row["prompts"].strip()
            label = QUESTION_LABEL.match(prompt)
            if label and 1 <= int(label[1]) <= 12:
                question_id = f"QUESTION{int(label[1])}"
                if question_id in results:
                    raise ValueError(f"Duplicate question ID: {question_id}")
                results[question_id] = index.search_bm25(prompt[label.end():].strip(), top_k)

    expected_ids = [f"QUESTION{i}" for i in range(1, 13)]
    missing_ids = [question_id for question_id in expected_ids if question_id not in results]
    if missing_ids:
        raise ValueError(f"Missing Ewha questions: {', '.join(missing_ids)}")
    return {question_id: results[question_id] for question_id in expected_ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chunks", help="Path to the team's ewha.txt")
    queries = parser.add_mutually_exclusive_group(required=True)
    queries.add_argument("--query", help="Question to search")
    queries.add_argument("--questions-csv", help="Path to test_samples.csv")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--output", type=Path, help="Write results to a UTF-8 JSON file")
    args = parser.parse_args()
    index = BM25Index(load_chunks(args.chunks))
    if args.questions_csv:
        results = search_ewha_samples(index, args.questions_csv, args.top_k)
    else:
        results = index.search_bm25(args.query, args.top_k)
    output = json.dumps(results, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(output + "\n", encoding="utf-8")
    else:
        print(output)


if __name__ == "__main__":
    main()
