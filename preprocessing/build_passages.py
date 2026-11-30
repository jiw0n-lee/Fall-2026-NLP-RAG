"""Export the shared Ewha passage data (the chunks the pipeline indexes) for the BM25 and embedding parts.

Outputs (same content, three formats):
  data/ewha.txt     plain text, one block per passage (the file handed to teammates)
  data/ewha.jsonl   one JSON object per line
  data/ewha.csv     utf-8-sig, opens in Excel
Fields: id, chapter, article, part, pages, text
  id       ewha-0001 ... (stable as long as the chunking rules do not change)
  chapter  chapter heading (제N장 ...) or the addendum/appendix header (부칙(...), [별표 N])
  article  article name, e.g. 제26조(휴학); for addenda/appendices the header itself
  part     1, 2, ... when a long article is split into overlapping windows
  pages    source pages in ewha.pdf
  text     chunk text given to search and to the LLM ([chapter] prefix + article text, tables as sentences)

Usage: python -m preprocessing.build_passages
"""
import csv
import json

from .ewha import FINAL, load_chunks


def main():
    FIELDS = ["id", "chapter", "article", "part", "pages", "text"]
    chunks = load_chunks("ewha.pdf", **FINAL)
    with open("data/ewha.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps({k: c[k] for k in FIELDS}, ensure_ascii=False) + "\n")
    with open("data/ewha.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(FIELDS)
        for c in chunks:
            w.writerow([c["id"], c["chapter"], c["article"], c["part"], ",".join(map(str, c["pages"])), c["text"]])
    with open("data/ewha.txt", "w", encoding="utf-8") as f:
        for c in chunks:
            pages = f"p.{c['pages'][0]}" + (f"-{c['pages'][-1]}" if len(c["pages"]) > 1 else "")
            f.write(f"=== {c['id']} | {c['article']} | part {c['part']} | {pages} ===\n{c['text']}\n\n")
    print(f"{len(chunks)} passages -> data/ewha.txt, data/ewha.jsonl, data/ewha.csv")


if __name__ == "__main__":
    main()
