"""Repeated end-to-end evaluation on the course 25 EWHA + 25 MMLU set."""
import argparse
import csv
import hashlib
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from pipeline import rag
from pipeline.review import write_table
from run import run_once

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "data/test_samples.csv"
DIGESTS = {"dbb144aabf5f683fc48bd4df7ab5229e7fa6707d5962b2a9327ca29e0406341b",
           "06c9398b394deb9a88589c97f62822c61ff6536658fac45ef6d2fd30bda53e5c"}


def table(path, rows):
    write_table(path, list(rows[0]), rows)


def evaluate(args, number):
    start = time.monotonic()
    details = run_once(args)
    with args.output.with_suffix(".review.csv").open(encoding="utf-8-sig", newline="") as f:
        reviews = list(csv.DictReader(f))
    with args.output.with_suffix(".calls.jsonl").open(encoding="utf-8") as f:
        logs = [json.loads(line) for line in f]
    if len(details) != 50 or any(x["result"] == "ungraded" for x in reviews):
        raise ValueError("Expected 50 graded questions")
    rows = []
    for i, (r, d) in enumerate(zip(reviews, details, strict=True)):
        if d["calls"] > 5 or (d["prompt_changed"] and d["source"] != "wiki"):
            raise RuntimeError("Unexpected prompt or call budget")
        if args.experiment in ("E00", "E01", "D11"):
            expected = args.experiment != "E00" and d["source"] == "wiki"
            if d["prompt_changed"] != expected:
                raise RuntimeError("Unexpected prompt change")
        rows.append(dict(run=number, experiment=args.experiment, question_id=r["question_id"],
                         group="EWHA" if i < 25 else "MMLU", route=d["route"], domain=d["domain"],
                         changed=d["prompt_changed"], chosen=r["chosen_option"], gold=r["correct_option"],
                         correct=int(r["result"] == "correct"), fallback=d.get("answer_fallback", False)))
    metrics = dict(run=number, experiment=args.experiment)
    for group in ("EWHA", "MMLU", "overall"):
        subset = [r for r in rows if group == "overall" or r["group"] == group]
        count = sum(r["correct"] for r in subset)
        metrics[group + "_correct"] = count
        metrics[group + "_pct"] = 100 * count / len(subset)
    metrics.update(mean_calls=statistics.mean(d["calls"] for d in details),
                   max_calls=max(d["calls"] for d in details),
                   chat_errors=sum(bool(log.get("api_error")) for log in logs),
                   fallbacks=sum(r["fallback"] for r in rows),
                   changed=sum(r["changed"] for r in rows),
                   seconds=round(time.monotonic() - start, 2))
    return metrics, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--modes", nargs="+", choices=rag.d11.MODES, default=["E00", "E01"])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.runs < 1 or len(set(args.modes)) != len(args.modes):
        parser.error("Use positive runs and distinct modes")
    dataset = next((p for p in (INPUT, INPUT.with_name("testset.csv"))
                    if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() in DIGESTS), None)
    if dataset is None:
        parser.error("Place the original 50-row testset.csv or merged test_samples.csv in data/. For other files use run.py.")
    print("Input:", dataset)
    root = args.out or ROOT / "results" / datetime.now().strftime("compare_%Y%m%d_%H%M%S_%f")
    root.mkdir(parents=True, exist_ok=False)
    print("Results:", root, flush=True)
    defaults = argparse.ArgumentParser()
    rag.add_arguments(defaults)
    settings = defaults.parse_args([])
    settings.input = dataset
    metrics, questions = [], []
    for number in range(1, args.runs + 1):
        for mode in args.modes:
            settings.experiment = mode
            settings.output = root / mode / f"run_{number:02}" / "responses.csv"
            result, records = evaluate(settings, number)
            print(result, flush=True)
            metrics.append(result)
            questions.extend(records)
            table(root / "rounds.csv", metrics)
            table(root / "questions.csv", questions)
            summaries = []
            for name in dict.fromkeys(r["experiment"] for r in metrics):
                group = [r for r in metrics if r["experiment"] == name]
                s = dict(experiment=name, runs=len(group))
                for field in ("EWHA_pct", "MMLU_pct", "overall_pct", "seconds", "mean_calls"):
                    values = [r[field] for r in group]
                    s[field + "_mean"] = round(statistics.mean(values), 3)
                    s[field + "_sd"] = round(statistics.stdev(values), 3) if len(group)>1 else ""
                s["chat_errors"] = sum(r["chat_errors"] for r in group)
                s["fallbacks"] = sum(r["fallbacks"] for r in group)
                summaries.append(s)
            table(root / "summary.csv", summaries)


if __name__ == "__main__":
    main()
