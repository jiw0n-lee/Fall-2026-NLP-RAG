"""학칙 RAG pipeline: hybrid retrieval (team retriever) + year-first table selection + one Solar call.

Steps for one question
  1. remove the "QUESTIONn)" prefix
  2. retrieve_ewha(method="hybrid"): BM25 top-10 + solar-embedding FAISS top-10, merged with RRF (k=60)
  3. year-first selection: if the question names "YYYY학년도", admission-quota tables (입학정원(YYYY학년도))
     of that year come first, quota tables of other years are dropped; then the top 5 chunks
  4. Solar (solar-mini4, T=0, reasoning_effort="none", max_tokens 4096) with SYSTEM_PROMPT
  5. answer = the [ANSWER] tag; if it is missing, the last "Selected: (X)" line
"""
import os
import re
import sys

from .answers import option_letters, read_answer
from .llm import CallBudget, client
from .prompt import MAX_TOKENS, SYSTEM_PROMPT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RETRIEVER_DIR = os.path.join(ROOT, "retriever")
sys.path.insert(0, RETRIEVER_DIR)
from ewha_retriever import initialize_ewha, retrieve_ewha  # noqa: E402

K = 5
QPREFIX = re.compile(r"^\s*QUESTION\s*\d+\s*\)\s*", re.IGNORECASE)
QYEAR = re.compile(r"(\d{4})학년도")
TYEAR = re.compile(r"입학정원\((\d{4})학년도\)")
SELECTED = re.compile(r"Selected:\s*\(([A-J])\)")

_R = None


def retriever():
    global _R
    if _R is None:
        _R = initialize_ewha(client=client(), data_path=os.path.join(RETRIEVER_DIR, "ewha.txt"),
                             index_dir=os.path.join(RETRIEVER_DIR, "ewha_index"))
    return _R


def table_year(chunk_id):
    """year of an admission-quota table chunk, None for any other chunk"""
    m = TYEAR.search(retriever().chunk_lookup[chunk_id]["text"][:400])
    return m.group(1) if m else None


def select_year_first(question, ranked):
    """same-year quota tables first (RRF order, then the table's other parts by BM25 rank),
    other years' quota tables dropped, then the top K. Questions without a year: top K unchanged."""
    years = set(QYEAR.findall(question))
    if not years:
        return ranked[:K]
    r = retriever()
    same = [c for c in ranked if table_year(c) in years]
    order = [h["chunk_id"] for h in r.bm25.search_bm25(question, top_k=len(r.chunks))]
    same += [c for c in order if table_year(c) in years and c not in same]
    rest = [c for c in ranked if table_year(c) is None]
    return (same + rest)[:K]


def build_context(ids):
    """the team retriever's format: "[n]\\nPage: p\\n<chunk text>" """
    parts = []
    for n, cid in enumerate(ids, 1):
        ch = retriever().chunk_lookup[cid]
        parts.append(f"[{n}]\nPage: {', '.join(map(str, ch['pdf_pages']))}\n{ch['text']}")
    return "\n\n".join(parts)


def retrieve(question):
    retriever()
    det = retrieve_ewha(question, top_k=K, method="hybrid", return_details=True)
    ids = select_year_first(question, det["ranked_ids"])
    return build_context(ids), ids


def solve(prompt, qid="q", log_fh=None):
    """returns dict(response, answer, status, context, chunk_ids) for one question"""
    question = QPREFIX.sub("", prompt.strip()).strip()
    context, ids = retrieve(question)
    user = (f"Context:\n{context}\n\nQuestion:\n{question}\n\n"
            "Instruction: Analyze the question and choose the best option.")
    out = CallBudget(qid, log_fh).chat(
        [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
        temperature=0.0, max_tokens=MAX_TOKENS, reasoning_effort="none", role="ewha")
    letters = option_letters(prompt)
    ans = read_answer(out, letters)
    choice, status = ans.choice, ans.status
    if choice is None:
        sel = SELECTED.findall(out or "")
        if sel and sel[-1] in letters:
            choice, status = sel[-1], "selected_fallback"
    return dict(response=out, answer=choice, status=status, context=context, chunk_ids=ids)
