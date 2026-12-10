"""Write readable evaluation tables alongside the submission CSV."""
import csv
import re

from mmlu.data_loader import parse_question

FIELDS = (
    "question_number", "question_id", "result", "chosen_option", "chosen_text",
    "correct_option", "correct_text", "question", "route", "first_source",
)
MARKER = re.compile(r"(?:^|\s|\|)\(([A-J])\)\s*")
LABEL = re.compile(r"\(?([A-J])\)?")


def readable_question(qid, prompt):
    try:
        parsed = parse_question(qid, prompt)
        return parsed.text, dict(parsed.choices)
    except ValueError:
        markers = list(MARKER.finditer(prompt))
        if not markers:
            return prompt, {}
        choices = {}
        for i, marker in enumerate(markers):
            end = markers[i + 1].start() if i + 1 < len(markers) else len(prompt)
            choices[marker[1]] = prompt[marker.end():end].strip()
        return prompt[:markers[0].start()].strip(), choices


def write_table(path, columns, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def write_review(output, questions, details):
    rows = []
    for i, ((qid, prompt, expected), detail) in enumerate(zip(questions, details, strict=True), 1):
        match = LABEL.fullmatch(expected.strip())
        correct = match[1] if match else ""
        chosen = detail.get("answer") or ""
        question, options = readable_question(qid, prompt)
        result = "correct" if correct and chosen == correct else "wrong" if correct else "ungraded"
        rows.append({
            "question_number": i, "question_id": qid, "result": result,
            "chosen_option": chosen, "chosen_text": options.get(chosen, ""),
            "correct_option": correct, "correct_text": options.get(correct, ""),
            "question": question, "route": detail.get("route", ""),
            "first_source": detail.get("source", ""),
        })
    wrong = [row for row in rows if row["result"] == "wrong"]
    graded = sum(row["result"] != "ungraded" for row in rows)
    correct = graded - len(wrong)
    summary = {
        "total": len(rows), "graded": graded, "correct": correct, "wrong": len(wrong),
        "ungraded": len(rows) - graded, "accuracy_pct": round(100 * correct / graded, 2) if graded else "",
    }
    write_table(output.with_suffix(".review.csv"), FIELDS, rows)
    write_table(output.with_suffix(".errors.csv"), FIELDS, wrong)
    write_table(output.with_suffix(".summary.csv"), tuple(summary), [summary])
