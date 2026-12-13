"""Domain adaptation from the final D11 experiment in Prompt_수정_실험.ipynb."""
import json
import re
from pathlib import Path

from mmlu.data_loader import parse_question

CONFIG = json.loads(Path(__file__).with_name("d11_config.json").read_text(encoding="utf-8"))
MODES = ("E00", "E01", "D09", "D10", "D11")
RULES = {
    domain: [(re.compile(r"\b" + re.escape(k.lower()) + r"\b"), 2 if " " in k else 1)
             for k in sorted(set(keywords))]
    for domain, keywords in CONFIG["domain_keywords"].items()
}


def classify(question):
    try:
        parsed = parse_question("runtime", question)
        stem = parsed.text
        choices = [text for _, text in parsed.choices]
    except ValueError:
        stem, *choices = re.split(r"\([A-J]\)\s*", question)
    stem, options = stem.lower(), " ".join(choices).lower()
    scores = {}
    for domain, rules in RULES.items():
        scores[domain] = sum(
            weight * (2 * bool(pattern.search(stem)) + bool(pattern.search(options)))
            for pattern, weight in rules
        )
    best, second, *_ = sorted(scores, key=scores.get, reverse=True)
    return (best if scores[best] > scores[second] else "General"), scores


def adapt(system, question, source, mode):
    if mode not in MODES:
        raise ValueError(mode)
    domain, scores = classify(question) if source == "wiki" else ("", {})
    parts = []
    if source == "wiki":
        if mode in ("E01", "D10", "D11"):
            parts.append(CONFIG["domain_prompts"][domain].strip())
        if mode in ("E01", "D09", "D11"):
            parts.append(CONFIG["bias_prompt"].strip())
    instructions = "\n\n".join(filter(None, parts))
    original = system
    if instructions:
        system += "\n\n" + instructions + "\n\nKeep the original answer format."
    return system, dict(experiment=mode, domain=domain, domain_scores=scores,
                        prompt_changed=system != original,
                        original_prompt_characters=len(original), final_prompt_characters=len(system))
