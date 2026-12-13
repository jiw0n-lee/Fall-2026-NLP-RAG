
"""Contrastive retrieval and adaptive evidence filtering for MMLU."""

import math
import re

from mmlu.data_loader import parse_question


STOPWORDS = set("""
a an the is are was were be been being
of to in on at for from by with as
and or but if then than that this these those
it its they them their he she his her
what which who whom whose when where why how
does do did can could should would may might
will shall must not all any some each
following statement statements answer answers
correct incorrect best most least question
""".split())


# ============================================================
# Text Processing
# ============================================================

def tokens(text):
    return [
        word.lower()
        for word in re.findall(
            r"[A-Za-z][A-Za-z0-9'-]*",
            str(text)
        )
        if word.lower() not in STOPWORDS
        and len(word) > 1
    ]


def split_question(text):
    try:
        parsed = parse_question(text, "experiment")

        return (
            parsed.text,
            [choice[1] for choice in parsed.choices]
        )

    except Exception:
        parts = re.split(r"\([A-J]\)\s*", text)
        return parts[0], parts[1:]


def unique_words(words):
    return list(dict.fromkeys(words))


def option_keywords(choices, limit=3):
    result = []

    for choice in choices:
        words = unique_words(tokens(choice))
        result.append(" ".join(words[:limit]))

    return [item for item in result if item]


# ============================================================
# Contrastive Retrieval
# ============================================================

def build_contrastive_query(original_query, question):
    """Expand a query with option-specific contrastive keywords."""

    _, choices = split_question(question)

    keywords = option_keywords(
        choices,
        limit=3
    )

    return (
        original_query
        + " "
        + " ; ".join(keywords)
        + " definitions differences distinctions"
    ).strip()


# ============================================================
# Evidence Relevance Scoring
# ============================================================

def evidence_terms(text):
    result = []

    for word in tokens(text):
        if len(word) > 5 and word.endswith("ies"):
            word = word[:-3] + "y"

        elif len(word) > 4 and word.endswith("s"):
            word = word[:-1]

        result.append(word)

    return set(result)


def evidence_overlap(query, text):
    q = evidence_terms(query)
    d = evidence_terms(text)

    if not q or not d:
        return 0.0

    return len(q & d) / math.sqrt(
        len(q) * len(d)
    )


def split_sentences(text):
    return [
        sentence.strip()
        for sentence in re.split(
            r"(?<=[.!?])\s+|\n+",
            text
        )
        if sentence.strip()
    ]


def score_sentence(sentence, stem, choices):
    stem_score = evidence_overlap(
        stem,
        sentence
    )

    option_scores = [
        evidence_overlap(choice, sentence)
        for choice in choices
    ]

    option_score = max(
        option_scores or [0.0]
    )

    definition_score = float(
        bool(re.search(
            r"\b(refers to|defined as|means|"
            r"distinguished from|differs from|"
            r"whereas|unlike|consists of)\b",
            sentence,
            flags=re.IGNORECASE
        ))
    )

    return (
        0.65 * stem_score
        + 0.30 * option_score
        + 0.05 * definition_score
    )


def passage_relevance(passage, stem, choices):
    title = passage.get("title", "")
    text = passage.get("text", "")

    sentences = split_sentences(text)

    stem_score = evidence_overlap(
        stem,
        title + " " + text
    )

    title_score = evidence_overlap(
        stem,
        title
    )

    sentence_score = max(
        [
            score_sentence(sentence, stem, choices)
            for sentence in sentences
        ] or [0.0]
    )

    option_score = max(
        [
            evidence_overlap(
                choice,
                title + " " + text
            )
            for choice in choices
        ] or [0.0]
    )

    return (
        0.35 * stem_score
        + 0.15 * title_score
        + 0.35 * sentence_score
        + 0.15 * option_score
    )


# ============================================================
# Sentence-Level Evidence Filtering
# ============================================================

def filter_passage(passage, stem, choices, ratio):
    """Preserve relevant sentences and essential logical context."""

    item = dict(passage)

    original_text = item.get("text", "")
    sentences = split_sentences(original_text)

    if len(sentences) <= 4:
        return item

    scores = [
        score_sentence(sentence, stem, choices)
        for sentence in sentences
    ]

    if max(scores, default=0.0) == 0:
        return item

    keep_count = max(
        4,
        math.ceil(len(sentences) * ratio)
    )

    ranked_indices = sorted(
        range(len(sentences)),
        key=lambda index: (
            -scores[index],
            index
        )
    )

    selected = set(
        ranked_indices[:keep_count]
    )

    # Preserve the introductory sentence.
    selected.add(0)

    # Preserve adjacent context around the strongest sentence.
    strongest = ranked_indices[0]

    if strongest > 0:
        selected.add(strongest - 1)

    if strongest + 1 < len(sentences):
        selected.add(strongest + 1)

    # Preserve sentences containing explicit logical qualifiers.
    for index, sentence in enumerate(sentences):

        if re.search(
            r"\b(not|except|unless|however|"
            r"although|whereas|only|never)\b",
            sentence,
            flags=re.IGNORECASE
        ):
            if scores[index] > 0:
                selected.add(index)

    # Preserve the original sentence order.
    filtered_text = " ".join(
        sentence
        for index, sentence in enumerate(sentences)
        if index in selected
    )

    if filtered_text:
        item["text"] = filtered_text

    return item


# ============================================================
# Adaptive Evidence Filtering
# ============================================================

def adaptive_evidence(passages, stem, choices):
    """Adjust sentence retention according to relative relevance."""

    relevance_scores = [
        passage_relevance(
            passage,
            stem,
            choices
        )
        for passage in passages
    ]

    strongest = max(
        relevance_scores,
        default=0.0
    )

    if strongest <= 0:
        return passages

    result = []

    for passage, relevance in zip(
        passages,
        relevance_scores
    ):
        relative_score = relevance / strongest

        # Preserve strong evidence without compression.
        if relative_score >= 0.75:
            result.append(dict(passage))

        # Apply mild compression to medium-relevance evidence.
        elif relative_score >= 0.40:
            result.append(
                filter_passage(
                    passage,
                    stem,
                    choices,
                    ratio=0.80
                )
            )

        # Apply stronger compression to weak evidence.
        else:
            result.append(
                filter_passage(
                    passage,
                    stem,
                    choices,
                    ratio=0.50
                )
            )

    return result


# ============================================================
# MMLU-Only Integration Interface
# ============================================================

def apply_adaptive_filtering(passages, question):
    """Filter Wikipedia evidence without modifying EWHA evidence."""

    if not passages or not question:
        return passages

    # Never modify EWHA or mixed-source evidence.
    if not all(
        str(passage.get("source", "")).lower() == "wiki"
        for passage in passages
    ):
        return passages

    stem, choices = split_question(question)

    original_ids = [
        str(passage.get("id", ""))
        for passage in passages
    ]

    optimized = adaptive_evidence(
        passages,
        stem,
        choices
    )

    optimized_ids = [
        str(passage.get("id", ""))
        for passage in optimized
    ]

    # Preserve document count, identity, and order.
    assert len(optimized) == len(passages)
    assert original_ids == optimized_ids

    return optimized
