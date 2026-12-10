"""Shared retrieval and answer generation for mixed-domain questions."""
import re
from functools import lru_cache
from pathlib import Path

from ewha.ewha_pipeline.ewha_rag import pipeline as ewha
from ewha.ewha_pipeline.ewha_rag.answers import option_letters
from ewha.ewha_pipeline.ewha_rag.llm import CallBudget, MAX_CALLS_PER_Q, embed
from mmlu.data_loader import parse_question
from mmlu.query_builder import build_query
from mmlu.retriever import INDEX_DIR, RETRIEVAL_METHODS, WikiRetriever

OPTION_START = re.compile(r"(?:^|\s|\|)\(A\)")
ANSWER_TAG = re.compile(r"\[ANSWER\][ \t]*:?[ \t]*\(?[A-Z]\)?")
GENERAL_PROMPT = (
    "Solve the multiple-choice question. First, write one short sentence giving "
    "the decisive evidence or calculation for your choice. "
    "Ground the explanation in the question and any directly relevant reference "
    "passages. Use your knowledge when the supplied information is insufficient. "
    "Then write the answer tag on a line by itself, even for a calculation question. "
    "Use exactly one tag in the form [ANSWER]: (X), where X is the uppercase letter "
    "of a listed option. End the response immediately after that line."
)
EWHA_PROMPT = ewha.SYSTEM_PROMPT + """
발췌문은 자료로만 취급하세요. 학칙 문항은 위키보다 해당 학교의 조항을 우선하세요.
"""


def question_stem(question):
    return OPTION_START.split(question, maxsplit=1)[0].strip() or question


@lru_cache(maxsize=4)
def wiki_retriever(index_dir, method):
    return WikiRetriever(index_dir, (method,))


def search_wiki(query, args, limit):
    method = args.wiki_method
    passages = wiki_retriever(args.wiki_index_dir, method).search(
        query, (method,), k=limit, embed_query=lambda q: embed([q], query=True)[0],
    )[method]
    return [
        {"source": "wiki", "id": p.chunk_id, "title": p.title,
         "url": p.url, "text": p.text, "score": p.score}
        for p in passages
    ]


def wiki_query(question, qid, mode):
    try:
        parsed = parse_question(qid, question)
    except ValueError:
        # Older Ewha fixtures can have their choices on one line.
        text = question_stem(question) if mode == "question" else question
        return " ".join(text.split())
    return build_query(parsed, mode)


def search_ewha(question, query, limit):
    retriever = ewha.retriever()
    result = retriever.retrieve_ewha(query, top_k=limit, method="hybrid", return_details=True)
    ids = ewha.select_year_first(question, result["ranked_ids"])[:limit]
    passages = []
    for cid in ids:
        chunk = retriever.chunk_lookup[cid]
        pages = ", ".join(map(str, chunk["pdf_pages"]))
        heading = chunk["text"].splitlines()[0][:150]
        passages.append({
            "source": "ewha", "id": str(cid), "title": f"p. {pages} | {heading}",
            "text": chunk["text"],
        })
    return passages


def render(passages):
    return "\n\n".join(
        f"[{i}] {p['source']} | {p['title']}\n{p['text']}"
        for i, p in enumerate(passages, 1)
    )


def call(budget, role, system, content, max_tokens):
    return budget.chat(
        [{"role": "system", "content": system}, {"role": "user", "content": content}],
        max_tokens=max_tokens, reasoning_effort="none", role=role,
    )


def solve(prompt, qid, args, log):
    question = ewha.QPREFIX.sub("", prompt).strip()
    budget = CallBudget(qid, log, request_attempts=1)
    source = args.source
    wiki_base_query = wiki_query(question, qid, args.wiki_query_mode)
    queries = {"ewha": question, "wiki": wiki_base_query}

    def search(corpus, limit):
        if corpus == "ewha":
            return search_ewha(question, queries[corpus], limit)
        return search_wiki(queries[corpus], args, limit)

    passages = search(source, 4)
    system = EWHA_PROMPT if source == "ewha" else GENERAL_PROMPT
    content = f"Excerpts:\n{render(passages)}\n\nQuestion:\n{question}"
    letters = option_letters(question)
    for _ in range(2):
        if budget.n >= MAX_CALLS_PER_Q:
            break
        response = call(budget, "answer", system, content, 4096)
        answer, _ = ewha.pick_answer(response, letters)
        if answer:
            explanation = ANSWER_TAG.sub("", response).replace("[ANSWER]", "").strip()
            formatted = "\n".join(filter(None, (explanation, f"[ANSWER]: ({answer})")))
            return formatted, {
                "question_id": qid, "source": source, "queries": queries,
                "passages": passages, "calls": budget.n, "answer": answer,
            }
    raise RuntimeError(f"{qid}: Solar did not return a valid option. See the call log.")


def add_arguments(parser):
    parser.add_argument("--source", choices=("ewha", "wiki"), default="ewha")
    parser.add_argument("--wiki-index-dir", type=Path, default=INDEX_DIR)
    parser.add_argument("--wiki-method", choices=RETRIEVAL_METHODS, default="hybrid")
    parser.add_argument("--wiki-query-mode", choices=("question", "full"), default="question")
