"""Run the team RAG pipeline on a prompts CSV in input order."""
import argparse
import csv
import json
from pathlib import Path

from pipeline import rag
from pipeline.review import write_review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(__file__).parent / "data" / "test_samples.csv")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "results" / "responses.csv")
    rag.add_arguments(parser)
    args = parser.parse_args()
    run_once(args)


def run_once(args):
    with args.input.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if "prompts" not in (reader.fieldnames or []):
            raise ValueError("input must contain a prompts column")
        questions = [
            (row.get("question_id") or f"row-{i:04d}", row["prompts"], row.get("answers") or "")
            for i, row in enumerate(reader, 1)
        ]
    if args.output.resolve() == args.input.resolve():
        raise ValueError("input and output must be different files")
    if not questions or len({q[0] for q in questions}) != len(questions):
        raise ValueError("Input must contain questions with unique IDs")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    results = []
    review_details = []
    calls_path = args.output.with_suffix(".calls.jsonl")
    details_path = args.output.with_suffix(".details.jsonl")
    with calls_path.open("w", encoding="utf-8") as calls, details_path.open("w", encoding="utf-8") as details:
        for i, (qid, prompt, _) in enumerate(questions, 1):
            print(f"[{args.experiment}] {i}/{len(questions)} {qid}", flush=True)
            response, detail = rag.solve(prompt, qid, args, calls)
            results.append((qid, response))
            review_details.append(detail)
            details.write(json.dumps(detail, ensure_ascii=False) + "\n")
            details.flush()
    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("question_id", "responses"))
        writer.writerows(results)
    write_review(args.output, questions, review_details)
    return review_details


if __name__ == "__main__":
    main()
