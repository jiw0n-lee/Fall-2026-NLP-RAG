# Fall 2026 NLP — Retrieval-Augmented Question Answering

This project answers multiple-choice questions about Ewha Womans University regulations and MMLU-Pro topics. A grounded router checks whether Ewha regulations can resolve the question. For general questions, the system decides whether the supplied passage is sufficient or Wikipedia retrieval is needed.

**Mean accuracy across five runs on the 25-question evaluation set was 88.80% (22.2 correct answers per run).** See [Evaluation](#evaluation) for the domain results and runtimes.

## Environment

Use Python 3.10 or later and an Upstage API key with access to chat and embedding models. Run all commands from the repository root, where [run.py](run.py) is located.

| Component | Model or dependency |
| --- | --- |
| Routing, evidence assessment, query expansion and answer generation | `solar-mini4-260922` |
| Query embeddings at inference time | `solar-embedding-2-query` |
| Document embeddings in the prebuilt indexes | `solar-embedding-2-passage` |
| Python packages | `faiss-cpu`, `numpy`, `openai`, `pandas`, `rank-bm25` |

The [requirements file](ewha/ewha_pipeline/requirements.txt) specifies package names without exact versions. The original evaluation environment's package versions are unavailable. To record a new environment, run `python --version` and `python -m pip freeze`.

## Quick start

### 1. Install dependencies

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
```

### 2. Configure Upstage access

Create a local file named `.env` next to `run.py` and replace the placeholder with your key.

```dotenv
UPSTAGE_API_KEY=your_api_key_here
```

Alternatively, set the environment variable in the same PowerShell session used to run the script.

```powershell
$env:UPSTAGE_API_KEY = "your_api_key_here"
```

The environment variable takes precedence. If you see `Set UPSTAGE_API_KEY environment variable`, check the current directory and make sure the file is named `.env` rather than `.env.txt`. Keep credentials out of Git and exclude `.env` from the submission ZIP.

### 3. Prepare the input

Create a `data` directory next to `run.py` and save the course-provided CSV as `data/test_samples.csv`. The repository includes the processed documents and indexes. You can run inference without downloading raw sources or rebuilding embeddings.

### 4. Run the integrated pipeline

```sh
python run.py --input data/test_samples.csv --output results/responses.csv
```

With these default paths, `python run.py` is equivalent. The script creates the output directory automatically and writes the predictions after processing all questions.

## Input and output

Use a UTF-8 CSV with a header row. Enclose multiline prompts and fields containing commas in double quotes.

| Input column | Required | Purpose |
| --- | --- | --- |
| `prompts` | Yes | Question text and labeled answer choices |
| `question_id` | No | Preserved when present. Missing or empty IDs become `row-0001`, `row-0002`, etc., by row position. |
| `answers` | No | Reference labels used only for scoring after inference |

The primary output, `results/responses.csv`, preserves input order and contains `question_id` and `responses`. Each response includes a final choice such as `[ANSWER]: (B)`.

| Additional file in `results/` | Contents |
| --- | --- |
| `responses.calls.jsonl` | Chat call log |
| `responses.details.jsonl` | Routing decisions, retrieval evidence and answer status |
| `responses.review.csv` | Per-question predictions, labels and grading status |
| `responses.errors.csv` | Incorrect predictions among graded questions |
| `responses.summary.csv` | Counts and accuracy over graded questions |

Missing or unrecognized labels are marked `ungraded`. Accuracy is blank if no questions can be graded.

## System architecture

The [integrated pipeline](pipeline/rag.py) first retrieves up to three Ewha excerpts. Solar reads them alongside the question and all choices to decide whether the regulations determine the answer.

- **Ewha.** The system retrieves up to four regulation excerpts for the answer. When the question specifies an academic year, the selection logic prioritizes matching admission quota tables.
- **MMLU-Pro.** A rule-based check looks for a supplied source or a numerical rule with at least two numbers. Questions that fail this check go directly to Wikipedia search. For candidates that pass, Solar assesses whether the question contains enough evidence. The pipeline skips Wikipedia only if Solar returns `PASSAGE` and a quote of at least five words that occurs in the question stem and does not end in a question mark. Otherwise, it searches Wikipedia.

## Retrieval strategy

Both collections use BM25 for lexical matching and FAISS for vector similarity. The [Wikipedia retriever](mmlu/retriever.py) combines rankings through two stages of reciprocal rank fusion (RRF).

1. **Across retrieval methods.** For each query, combine BM25 and FAISS rankings. Each occurrence contributes `1 / (60 + rank)` to the passage score.
2. **Across queries.** Search with the original question stem and, when available, a Solar-generated expansion. Fuse the two hybrid rankings by passage ID and retain up to four passages. If expansion is unavailable, use the original ranking.

## Answer generation

The answer prompt asks Solar to reread the question and all options before selecting an answer. For MMLU-Pro, it prioritizes evidence that distinguishes the choices, such as a definition, exception or time constraint. If retrieved passages lack relevant evidence, the model can use the supplied text, calculation rules or background knowledge.

The pipeline allows up to five chat calls per question, excluding embedding requests. It checks the selected letter against the available choices and retries an invalid answer once if the call budget permits. If no valid choice is recovered, it returns the first option and records `answer_fallback: true` in the details log.

## Data sources

- **Ewha regulations.** The course-provided PDF was processed into [regulation passages](ewha/ewha_pipeline/retriever/ewha.txt) and a [FAISS index with metadata](ewha/ewha_pipeline/retriever/ewha_index/). See the [preprocessing notes](ewha/README.md) for the optional PDF extraction procedure.
- **English Wikipedia.** The [active index](mmlu/wiki_index/supplemental_build/) contains 2,022 passages from 85 articles collected through the MediaWiki Action API. The [original source archive](https://drive.google.com/file/d/1JiDWu5nz8xUmMNnmDphSVVre56GreDXj/view?usp=drivesdk) covers 69 articles. See `base/sources.json` and `additional/manifest.json` inside the archive for provenance. The remaining 16 articles contributed 155 passages. Their [raw responses](mmlu/wiki_index/supplemental_sources/) and [revision manifest](mmlu/wiki_index/supplemental_sources/manifest.json) are included in this repository.

Evaluation questions and answer keys were excluded from the retrieval collections. Previous-semester evaluation material was used during development to compare configurations.

## Evaluation

The evaluation covered 12 Ewha questions and 13 MMLU-Pro questions over five runs. Counts and elapsed times below are means per run for each group. Integrated covers all 25 questions.

| Group | Questions | Mean correct | Mean incorrect | Mean accuracy | Mean elapsed time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ewha | 12 | 12.0 | 0.0 | 100.00% | 32.43 s |
| MMLU-Pro | 13 | 10.2 | 2.8 | 78.46% | 24.49 s |
| **Integrated** | **25** | **22.2** | **2.8** | **88.80%** | **56.31 s** |

### Accuracy by run

| Run | Ewha | MMLU-Pro | Integrated |
| --- | ---: | ---: | ---: |
| 1 | 100.00% | 76.92% | 88.00% |
| 2 | 100.00% | 84.62% | 92.00% |
| 3 | 100.00% | 84.62% | 92.00% |
| 4 | 100.00% | 69.23% | 88.00% |
| 5 | 100.00% | 76.92% | 84.00% |
| **Mean** | **100.00%** | **78.46%** | **88.80%** |

The integrated column preserves the reported full-set scores. In runs 4 and 5, combining the domain counts would yield 84% and 88%, respectively, in the opposite order. Both series give the same five-run mean of 88.80%. The run-level records are needed to resolve the ordering.

## Reproducibility

One invocation processes one CSV once. To repeat the integrated evaluation, use the same labeled 25-question CSV for five runs and give each output a distinct name, such as `results/run1.csv` through `results/run5.csv`. This preserves the corresponding summaries and logs. Check that each summary has 25 graded rows before averaging `accuracy_pct`. For domain-only measurements, run the corresponding 12- and 13-question CSVs separately.

The script does not generate a five-run report or measure total elapsed time. Measure wall-clock time around each invocation. Model responses and latency can vary across API calls.
