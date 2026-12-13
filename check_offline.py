"""No network calls. Exercise retrieval, prompt assembly, CSV output and scoring."""
import csv
import hashlib
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import compare
from ewha.ewha_pipeline.ewha_rag import llm
from pipeline import rag, d11


def check():
    assert d11.classify("law psychology")[0] == "General"
    assert d11.classify("xyz")[0] == "General"
    assert d11.classify("law\n(A) psychology\n(B) other")[0] == "Law"
    for name, word in zip(d11.CONFIG["domain_keywords"], ["law","psychology","business","philosophy","history"]):
        assert d11.classify(word)[0] == name
    base = "original"
    for mode in d11.MODES:
        assert d11.adapt(base, "law", "ewha", mode)[0] == base
    assert d11.adapt(base, "law", "wiki", "D10")[0].startswith(base + "\n\nLegal reasoning")
    assert d11.adapt(base, "law", "wiki", "D09")[0] == d11.adapt(base, "xyz", "wiki", "E01")[0]
    assert d11.adapt(base, "law", "wiki", "D11")[0] == d11.adapt(base, "law", "wiki", "E01")[0]
    client = Mock()
    client.with_options.return_value = client
    answers = []
    def chat(messages, max_tokens, **kwargs):
        if max_tokens == 16:
            result = "EWHA" if len(answers) % 50 < 25 else "MMLU"
        elif max_tokens == 192:
            result = '{"decision":"SEARCH"}'
        elif max_tokens == 96:
            result = '["business","economics"]'
        else:
            assert max_tokens == 4096
            answers.append(messages[0]["content"])
            result = "[ANSWER]: (A)"
        return Mock(choices=[Mock(message=Mock(content=result))])
    client.chat.completions.create.side_effect = chat
    with patch.object(llm, "_client", client), tempfile.TemporaryDirectory() as directory:
        ewha = rag.ewha.retriever()
        wiki = rag.wiki_retriever(rag.INDEX_DIR, "hybrid")
        assert ewha.index.ntotal == 301 and wiki._faiss_index.ntotal == 2022
        assert ewha.index.d == wiki._faiss_index.d
        client.embeddings.create.return_value = Mock(data=[Mock(embedding=ewha.index.reconstruct(0))])
        output = Path(directory) / "comparison"
        fixture = Path(directory) / "sample.csv"
        with fixture.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["prompts", "answers"])
            for i in range(50):
                topic = "휴학" if i < 25 else "law"
                writer.writerow([f"QUESTION{i+1}) {topic}?\n(A) yes\n(B) no", "(A)"])
        digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
        with patch.object(compare, "INPUT", fixture), patch.object(compare, "DIGESTS", {digest}), patch.object(sys, "argv", ["compare.py", "--out", str(output)]), redirect_stdout(io.StringIO()):
            compare.main()
        assert len(answers) == 100
        assert answers[:25] == answers[50:75]
        for original, changed in zip(answers[25:50], answers[75:]):
            assert changed.startswith(original) and d11.CONFIG["bias_prompt"] in changed
        with (output / "rounds.csv").open(encoding="utf-8-sig") as f:
            runs = list(csv.DictReader(f))
        assert [r["changed"] for r in runs] == ["0","25"]
        assert all(r["chat_errors"] == r["fallbacks"] == "0" for r in runs)
        assert (output / "summary.csv").is_file()
    print("PASS: 2 x 50 questions, real local indexes, simulated API. No accuracy measured.")


if __name__ == "__main__":
    check()
