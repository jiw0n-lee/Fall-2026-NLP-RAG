# Methodology and Evaluation

See the [project README](../README.md) for setup and a summary of results.

## System Architecture

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "padding": 18}}}%%
flowchart TD
    I(["Input CSV<br/>Question + choices"]) --> P["Routing retrieval<br/>Top 3 passages"]
    P --> R{"Grounded Router<br/>Regulation-based?"}
    R -->|EWHA| E["Ewha regulations<br/>Hybrid retrieval"]
    R -->|MMLU| S{"Rule-based check<br/>Passage or calculation?"}
    S -->|Yes| V{"Sufficient passage?<br/>Valid quotation?"}
    S -->|No| W["Wikipedia retrieval<br/>Query expansion"]
    V -->|No| W
    V -->|Yes| D["Skip retrieval<br/>Use given information"]
    W --> F["Two-stage RRF<br/>Top 4 passages"]
    E --> A["Academic year priority<br/>Up to 4 passages"]
    A --> G["Solar Mini 4<br/>Answer generation"]
    D --> G
    F --> G
    G --> C["Validate answer<br/>Retry if needed"]
    C --> O(["Output CSV<br/>Input order"])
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

The router retrieves up to three regulation passages to choose a branch. The EWHA branch retrieves up to four passages for answer generation in a separate step. The MMLU branch uses the supplied information or Wikipedia evidence.

## Methodology

### 1. Grounded Routing and Evidence Assessment

The Grounded Router in [`pipeline/rag.py`](../pipeline/rag.py) examines the question, all answer choices, and retrieved regulation passages to select the appropriate domain. If the routing response does not match either expected label, the default EWHA branch is used.

- **EWHA:** Retrieves relevant academic regulations and prioritizes admission quota tables for the specified academic year when applicable.
- **MMLU:** Uses regular expressions to detect references to provided materials or calculation rules accompanied by at least two numerical values. If neither condition is met, the system proceeds directly to Wikipedia retrieval.

For MMLU questions that pass rule-based screening, Solar Mini 4 assesses whether the provided passage alone is sufficient to determine the answer. Wikipedia retrieval is skipped only when the model returns `PASSAGE` and its supporting quotation meets all three conditions:

1. The quotation contains at least five words.
2. The quotation does not end with a question mark.
3. The whitespace-normalized quotation appears verbatim in the question stem.

### 2. Hybrid Retrieval and Query Expansion

Both retrieval branches combine BM25 lexical retrieval with FAISS vector retrieval to capture exact term matches and semantic similarity.

The EWHA branch uses preprocessed, article-level regulation chunks. The MMLU branch uses English Wikipedia passages and applies two-stage Reciprocal Rank Fusion (RRF) through [`mmlu/retriever.py`](../mmlu/retriever.py) and the integrated pipeline:

1. **Retrieval-method fusion:** Combine BM25 and FAISS rankings for each query using the RRF score contribution `1 / (60 + rank)`.
2. **Query-level fusion:** Merge results from the original question-based query and the Solar-generated expanded query by passage ID, retaining up to four passages. If no valid expansion is produced, use the original retrieval results.

### 3. Answer Generation and Validation

The generation prompts instruct the model to re-read the question and all answer choices before making a final selection. For MMLU questions, the model prioritizes evidence that distinguishes the choices, such as definitions, exceptions, and temporal information. If retrieved passages do not contain relevant evidence, the model can rely on the provided passage, calculation rules, and relevant background knowledge.

The pipeline has a budget of **five chat model calls per question**, with separate embedding requests. If the extracted answer is missing or invalid, the pipeline makes one more generation call when the budget allows. If the answer is still invalid, it selects the first available choice and records `answer_fallback: true` in the detailed log.

The pipeline uses pretrained models without fine-tuning.

## Data Sources and Retrieval Corpora

- **Ewha Womans University academic regulations:** The course-provided PDF was preprocessed into [regulation passages](../ewha/ewha_pipeline/retriever/ewha.txt), accompanied by a [FAISS index and metadata](../ewha/ewha_pipeline/retriever/ewha_index/). See the [EWHA documentation](../ewha/README.md) for the PDF preprocessing procedure.
- **English Wikipedia:** The [supplemented index](../mmlu/wiki_index/supplemental_build/) contains 2,022 passages from 85 articles collected through the MediaWiki Action API. Source URLs, revisions, and collection dates for the initial 69 articles are recorded in `base/sources.json` and `additional/manifest.json` in the [original Wikipedia archive](https://drive.google.com/file/d/1JiDWu5nz8xUmMNnmDphSVVre56GreDXj/view?usp=drivesdk). A further 155 passages from 16 articles were added. The [raw API responses](../mmlu/wiki_index/supplemental_sources/) and [source manifest](../mmlu/wiki_index/supplemental_sources/manifest.json) for these additional articles are included in the repository.

Evaluation questions and ground-truth answers were excluded from the retrieval corpora. Evaluation materials from a previous semester were used during development to compare configurations.

## Models and Dependencies

| Component | Model or package |
| --- | --- |
| Routing, passage assessment, query expansion, and answer generation | `solar-mini4-260922` |
| Query embeddings | `solar-embedding-2-query` |
| Document embeddings used for indexing | `solar-embedding-2-passage` |
| Python dependencies | `faiss-cpu`, `numpy`, `openai`, `pandas`, `rank-bm25` |

The [requirements file](../ewha/ewha_pipeline/requirements.txt) leaves package versions unpinned. The exact evaluation environment is unavailable. Use `python --version` and `python -m pip freeze` to record the environment for a new run.

## Output Files

The main output, `results/responses.csv`, contains two columns: `question_id` and `responses`. A response may include an explanation, followed by the selected answer choice on the final line, e.g., `[ANSWER]: (B)`.

The pipeline also writes the following evaluation and debugging files beside the main CSV.

| File | Description |
| --- | --- |
| `responses.calls.jsonl` | Per-question language model call logs |
| `responses.details.jsonl` | Routing decisions, retrieved evidence, and answer processing status |
| `responses.review.csv` | Predictions, ground-truth answers, and grading results |
| `responses.errors.csv` | Incorrectly answered questions with available ground truth |
| `responses.summary.csv` | Total questions, graded questions, correct and incorrect counts, and accuracy |

Questions with missing or unrecognized ground-truth answers are marked as `ungraded` and excluded from accuracy calculations. Accuracy is left blank if no questions can be graded.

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

The Overall column shows the original recorded values. The domain counts imply 84% for Run 4 and 88% for Run 5. Both calculations give the same five-run mean of 88.80%. The original run logs are needed to resolve the discrepancy.

## Reproducing the Evaluation

Each invocation of `run.py` processes the input CSV once. To reproduce the five-run evaluation, use the same 25-question CSV with ground-truth answers and specify a different output path for each run, from `results/run1.csv` through `results/run5.csv`. This preserves the summary and logs for each run.

Confirm that the `graded` value is 25 in each `.summary.csv` file, then calculate the mean of the five `accuracy_pct` values. For separate domain-level evaluation, run the pipeline on the 12 EWHA and 13 MMLU-Pro questions in separate CSV files.

Total runtime and five-run averages are not automatically aggregated by the program. Measure elapsed time separately from the start to the end of each run. Results and runtimes may vary depending on API responses.
