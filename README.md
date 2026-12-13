# Retrieval-Augmented Question Answering for Ewha University Regulations and MMLU-Pro

**Fall 2026 Natural Language Processing Course Project | Ewha Womans University**

This project implements a retrieval-augmented generation (RAG) system for multiple-choice question answering across two domains: Ewha Womans University academic regulations and MMLU-Pro. The system first determines whether a question requires university-specific regulations. For general knowledge questions, it assesses whether the provided passage is sufficient to answer the question and retrieves external evidence from English Wikipedia when necessary.

Across five evaluation runs on 25 questions (12 Ewha and 13 MMLU-Pro), the system achieved an average accuracy of **88.80%**, with an average of 22.2 correct answers.

## System Architecture

```mermaid
flowchart TD
    I(["Input CSV: question and all answer choices"]) --> P["Retrieve up to 3 regulation passages for routing"]
    P --> R{"Grounded Router<br/>Can university regulations determine the answer?"}
    R -->|EWHA| E["Hybrid retrieval<br/>Ewha university regulations"]
    R -->|MMLU| S{"Rule-based screening<br/>Provided passage or calculation rules?"}
    S -->|Yes| V{"Passage sufficiency assessment<br/>and quotation verification passed?"}
    S -->|No| W["English Wikipedia retrieval<br/>Original and expanded queries"]
    V -->|No| W
    V -->|Yes| D["Skip Wikipedia retrieval<br/>Use the passage and question conditions"]
    W --> F["Two-stage RRF<br/>Up to 4 Wikipedia passages"]
    E --> A["Prioritize relevant academic year<br/>Up to 4 regulation passages"]
    A --> G["Solar Mini 4: answer generation<br/>Re-read the question and choices"]
    D --> G
    F --> G
    G --> C["Validate answer choice<br/>Retry once if necessary"]
    C --> O(["Output CSV in input order"])
    classDef io fill:#172D47,stroke:#172D47,color:#FFFFFF
    classDef common fill:#F1F5F9,stroke:#94A3B8,color:#172D47
    classDef route fill:#EDE9FE,stroke:#8B5CF6,color:#432681
    classDef ewha fill:#DDF6EE,stroke:#159679,color:#075B49
    classDef wiki fill:#E5F0FF,stroke:#4783D1,color:#163E78
    classDef direct fill:#FFF2CF,stroke:#D29A26,color:#754509
    class I,O io
    class P,G,C common
    class R route
    class E,A ewha
    class S,V,W,F wiki
    class D direct
```

The regulation passages used for routing and answer generation serve different purposes. For every question, the router retrieves up to three regulation passages. Questions assigned to the EWHA branch trigger a separate retrieval step that provides up to four passages for answer generation. The regulation passages used for routing are not passed to the MMLU branch for answer generation.

## Repository Structure

| Path | Description |
| --- | --- |
| [`run.py`](run.py) | Entry point for batch inference and evaluation |
| [`pipeline/`](pipeline/) | Integrated routing, retrieval, answer generation, and evaluation |
| [`ewha/`](ewha/) | Academic regulation preprocessing, retrieval, and domain-specific QA |
| [`mmlu/`](mmlu/) | Wikipedia indexing, query construction, and hybrid retrieval |

## Requirements

Python 3.10 or later and an Upstage API key are required. The retrieval documents and prebuilt indices are included in the repository, so downloading the original documents or regenerating embeddings is not necessary for inference. An internet connection is required for API calls.

| Component | Model or package |
| --- | --- |
| Routing, passage assessment, query expansion, and answer generation | `solar-mini4-260922` |
| Query embeddings | `solar-embedding-2-query` |
| Document embeddings used for indexing | `solar-embedding-2-passage` |
| Python dependencies | `faiss-cpu`, `numpy`, `openai`, `pandas`, `rank-bm25` |

Package versions are not pinned in the [requirements file](ewha/ewha_pipeline/requirements.txt), and the exact versions used during evaluation are not recorded in the repository. To inspect the current environment, use `python --version` and `python -m pip freeze`.

## Getting Started

Run all commands from the repository root, where [run.py](run.py) is located.

### 1. Install dependencies

```bash
python -m pip install -r ewha/ewha_pipeline/requirements.txt
```

### 2. Configure the API key

Create a `.env` file in the repository root and replace the placeholder with your Upstage API key:

```dotenv
UPSTAGE_API_KEY=your_api_key_here
```

Alternatively, set the environment variable directly in Windows PowerShell:

```powershell
$env:UPSTAGE_API_KEY = "your_api_key_here"
```

An existing environment variable takes precedence over the value in `.env`. If you encounter the error `Set UPSTAGE_API_KEY environment variable`, check your working directory and ensure that the file is named `.env`, not `.env.txt`.

**Do not include your API key or .env file in Git or submission archives.**

### 3. Prepare the input CSV

Create a `data/` directory in the repository root and save the course-provided CSV as `data/test_samples.csv`. Use UTF-8 encoding and quote any fields containing commas or line breaks.

| Column | Required | Description |
| --- | --- | --- |
| `prompts` | Yes | Question text and all answer choices |
| `question_id` | No | Question identifier. Missing or empty IDs are generated in input order, e.g., `row-0001`. |
| `answers` | No | Ground-truth answers for evaluation; not used during answer generation |

### 4. Run the pipeline

```bash
python run.py --input data/test_samples.csv --output results/responses.csv
```

When using the default paths, simply run:

```bash
python run.py
```

The program creates the output directory automatically, processes all questions, and saves the final CSV in input order.

## Output Files

The main output, `results/responses.csv`, contains two columns: `question_id` and `responses`. A response may include an explanation, followed by the selected answer choice on the final line, e.g., `[ANSWER]: (B)`.

Additional files are generated for evaluation and error analysis:

| File | Description |
| --- | --- |
| `responses.calls.jsonl` | Per-question language model call logs |
| `responses.details.jsonl` | Routing decisions, retrieved evidence, and answer processing status |
| `responses.review.csv` | Predictions, ground-truth answers, and grading results |
| `responses.errors.csv` | Incorrectly answered questions with available ground truth |
| `responses.summary.csv` | Total questions, graded questions, correct and incorrect counts, and accuracy |

Questions with missing or unrecognized ground-truth answers are marked as `ungraded` and excluded from accuracy calculations. Accuracy is left blank if no questions can be graded.

## Methodology

### 1. Grounded Routing and Evidence Assessment

The Grounded Router in [`pipeline/rag.py`](pipeline/rag.py) examines the question, all answer choices, and retrieved regulation passages to select the appropriate domain. If the routing response does not match either expected label, the default EWHA branch is used.

- **EWHA:** Retrieves relevant academic regulations and prioritizes admission quota tables for the specified academic year when applicable.
- **MMLU:** Uses regular expressions to detect references to provided materials or calculation rules accompanied by at least two numerical values. If neither condition is met, the system proceeds directly to Wikipedia retrieval.

For MMLU questions that pass rule-based screening, Solar Mini 4 assesses whether the provided passage alone is sufficient to determine the answer. Wikipedia retrieval is skipped only when the model returns `PASSAGE` and its supporting quotation meets all three conditions:

1. The quotation contains at least five words.
2. The quotation does not end with a question mark.
3. The whitespace-normalized quotation appears verbatim in the question stem.

### 2. Hybrid Retrieval and Query Expansion

Both retrieval branches combine BM25 lexical retrieval with FAISS vector retrieval to capture exact term matches and semantic similarity.

The EWHA branch uses preprocessed, article-level regulation chunks. The MMLU branch uses English Wikipedia passages and applies two-stage Reciprocal Rank Fusion (RRF) through [`mmlu/retriever.py`](mmlu/retriever.py) and the integrated pipeline:

1. **Retrieval-method fusion:** Combine BM25 and FAISS rankings for each query using the RRF score contribution `1 / (60 + rank)`.
2. **Query-level fusion:** Merge results from the original question-based query and the Solar-generated expanded query by passage ID, retaining up to four passages. If no valid expansion is produced, use the original retrieval results.

### 3. Answer Generation and Validation

The generation prompts instruct the model to re-read the question and all answer choices before making a final selection. For MMLU questions, the model prioritizes evidence that distinguishes the choices, such as definitions, exceptions, and temporal information. If retrieved passages do not contain relevant evidence, the model can rely on the provided passage, calculation rules, and relevant background knowledge.

The system allows at most **five chat model calls per question**, excluding embedding requests. If the extracted answer is missing or does not match an available choice, the system retries once within the remaining call budget. If no valid answer is obtained, it selects the first available choice and records `answer_fallback: true` in the detailed log.

No model fine-tuning is required.

## Data Sources and Retrieval Corpora

- **Ewha Womans University academic regulations:** The course-provided PDF was preprocessed into [regulation passages](ewha/ewha_pipeline/retriever/ewha.txt), accompanied by a [FAISS index and metadata](ewha/ewha_pipeline/retriever/ewha_index/). See the [EWHA documentation](ewha/README.md) for the PDF preprocessing procedure.
- **English Wikipedia:** The [supplemented index](mmlu/wiki_index/supplemental_build/) contains 2,022 passages from 85 articles collected through the MediaWiki Action API. Source URLs, revisions, and collection dates for the initial 69 articles are recorded in `base/sources.json` and `additional/manifest.json` in the [original Wikipedia archive](https://drive.google.com/file/d/1JiDWu5nz8xUmMNnmDphSVVre56GreDXj/view?usp=drivesdk). A further 155 passages from 16 articles were added. The [raw API responses](mmlu/wiki_index/supplemental_sources/) and [source manifest](mmlu/wiki_index/supplemental_sources/manifest.json) for these additional articles are included in the repository.

Evaluation questions and ground-truth answers were excluded from the retrieval corpora. Evaluation materials from a previous semester were used during development to compare configurations.

## Evaluation Results

The system was evaluated over five runs on a 25-question set consisting of 12 EWHA questions and 13 MMLU-Pro questions. Correct and incorrect counts and elapsed times are averages per run.

| Domain | Questions | Mean Correct | Mean Incorrect | Mean Accuracy | Mean Runtime |
| --- | ---: | ---: | ---: | ---: | ---: |
| EWHA | 12 | 12.0 | 0.0 | 100.00% | 32.43 s |
| MMLU-Pro | 13 | 10.2 | 2.8 | 78.46% | 24.49 s |
| **Overall** | **25** | **22.2** | **2.8** | **88.80%** | **56.31 s** |

### Accuracy by Run

| Run | EWHA | MMLU-Pro | Overall |
| --- | ---: | ---: | ---: |
| 1 | 100.00% | 76.92% | 88.00% |
| 2 | 100.00% | 84.62% | 92.00% |
| 3 | 100.00% | 84.62% | 92.00% |
| 4 | 100.00% | 69.23% | 88.00% |
| 5 | 100.00% | 76.92% | 84.00% |
| **Mean** | **100.00%** | **78.46%** | **88.80%** |

The Overall column preserves the values recorded in the original evaluation table. Summing the domain-level correct counts yields 84% for Run 4 and 88% for Run 5, reversing the two reported overall values. Both calculations yield the same five-run mean of 88.80%. The original run logs are needed to resolve the discrepancy.

These results describe performance on the 25-question course evaluation set rather than the full MMLU-Pro benchmark.

## Reproducing the Evaluation

Each invocation of `run.py` processes the input CSV once. To reproduce the five-run evaluation, use the same 25-question CSV with ground-truth answers and specify a different output path for each run, from `results/run1.csv` through `results/run5.csv`. This preserves the summary and logs for each run.

Confirm that the `graded` value is 25 in each `.summary.csv` file, then calculate the mean of the five `accuracy_pct` values. For separate domain-level evaluation, run the pipeline on the 12 EWHA and 13 MMLU-Pro questions in separate CSV files.

Total runtime and five-run averages are not automatically aggregated by the program. Measure elapsed time separately from the start to the end of each run. Results and runtimes may vary depending on API responses.
