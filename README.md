# RAG for Ewha University Regulations and MMLU-Pro

Fall 2026 Natural Language Processing course project at Ewha Womans University.

This retrieval-augmented generation (RAG) system answers multiple-choice questions using Ewha’s academic regulations or English Wikipedia. For MMLU-Pro questions, it uses the supplied passage or calculation rules directly when they provide enough evidence. Both retrieval branches combine BM25 and FAISS, and Solar Mini 4 generates the final answer.

## Quick Start

You’ll need Python 3.10+, an Upstage API key, and an internet connection for API calls. The repository includes prebuilt retrieval indices. Run the commands below from the repository root.

1. Install dependencies.

   ```bash
   python -m pip install -r ewha/ewha_pipeline/requirements.txt
   ```

2. Add `UPSTAGE_API_KEY=your_api_key_here` to a local `.env` file in the repository root, or set `UPSTAGE_API_KEY` in your environment. Keep the key out of version control and submission archives.

3. Save the course-provided CSV as `data/test_samples.csv` (UTF-8). The `prompts` column must include each question and its answer choices. `question_id` is optional and defaults to IDs such as `row-0001`. Include `answers` to score the predictions.

4. Run the pipeline.

   ```bash
   python run.py
   ```

   Set `--input` and `--output` to use different paths. The default output is `results/responses.csv`, with `question_id` and `responses` in input order. Each response ends with an answer tag such as `[ANSWER]: (B)`. When the input includes valid answers, `results/responses.summary.csv` reports accuracy.

## Evaluation

Mean accuracy over five runs on the 25-question course evaluation set.

| Domain | Questions | Mean accuracy |
| --- | ---: | ---: |
| Ewha regulations | 12 | 100.00% |
| MMLU-Pro subset | 13 | 78.46% |
| **Overall** | **25** | **88.80%** |

## Project Files

- [Batch inference and evaluation](run.py) and the [integrated pipeline](pipeline/)
- [Ewha regulation preprocessing](ewha/README.md) and the [Wikipedia retriever](mmlu/retriever.py)
- [Architecture, data sources, output files, and evaluation details](docs/methodology-and-evaluation.md)
