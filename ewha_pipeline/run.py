"""Answer a CSV of 학칙 questions.

Usage: python run.py <questions.csv> <responses.csv> [--workers 4]
  questions.csv  column "prompts" (the "answers" column, if present, is not read)
  responses.csv  column "responses": Solar's full response. If the answer was read from a fallback (a repeated
                 [ANSWER] tag or a "선택: (X)" line), the line "[ANSWER]: (X)" is appended so eval.py reads it.
Also writes <responses>_detail.jsonl (answer, status, retrieved chunk ids, context) and logs/calls.jsonl.
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from ewha_rag.pipeline import retriever, solve

ap = argparse.ArgumentParser()
ap.add_argument("questions")
ap.add_argument("out")
ap.add_argument("--workers", type=int, default=4)
a = ap.parse_args()

df = pd.read_csv(a.questions)
os.makedirs("logs", exist_ok=True)
retriever()  # load the index once before the threads start
with open("logs/calls.jsonl", "a", encoding="utf-8") as log, ThreadPoolExecutor(a.workers) as ex:
    res = list(ex.map(lambda x: solve(x[1], qid=f"q{x[0] + 1}", log_fh=log), enumerate(df.prompts)))

responses = []
for r in res:
    resp = r["response"]
    if r["status"] in ("tag_fallback", "selected_fallback"):
        resp = resp.rstrip() + f"\n[ANSWER]: ({r['answer']})"
    responses.append(resp)
pd.DataFrame({"responses": responses}).to_csv(a.out, index=False)
with open(os.path.splitext(a.out)[0] + "_detail.jsonl", "w", encoding="utf-8") as f:
    for i, r in enumerate(res, 1):
        f.write(json.dumps(dict(q=i, answer=r["answer"], status=r["status"], chunk_ids=r["chunk_ids"],
                                context=r["context"]), ensure_ascii=False) + "\n")
print(f"{len(res)} questions -> {a.out}  (no answer: {sum(r['answer'] is None for r in res)})")
