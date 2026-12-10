# 위키 검색 방식 비교

동일한 50문항(EWHA 25, MMLU 25)에서 11개 작업 브랜치와 위키 검색 방식 3개를 비교했다.
각 브랜치에서 위키 검색 방식만 BM25·FAISS·하이브리드로 변경했다. 분류·검색 생략·쿼리 확장 흐름은 브랜치의 설정을 따른다.
위키 커버리지 브랜치는 이전 최고 기록과 같은 답변 전 재독 조건을 사용했다. 공통 기준점 브랜치는 위키 단일 출처로 실행했다.
학칙 검색 방식은 고정했다. 양쪽 출처를 조회하는 브랜치의 학칙 문항 점수에는 위키 결과 변화도 영향을 줄 수 있다.
동일한 모델 요청·검색 결과는 재사용했다. 오답 CSV에는 문항 번호, 고른 보기, 정답 보기와 검색 여부가 들어 있다.

[전체 정답률 CSV](accuracy-by-branch.csv)

| 브랜치 | BM25 | FAISS | 하이브리드 |
|---|---:|---:|---:|
| `mmlu-passage-first` | 44/50 · [정답률](mmlu-passage-first/bm25/accuracy.csv) · [오답](mmlu-passage-first/bm25/errors.csv) | 44/50 · [정답률](mmlu-passage-first/faiss/accuracy.csv) · [오답](mmlu-passage-first/faiss/errors.csv) | 44/50 · [정답률](mmlu-passage-first/hybrid/accuracy.csv) · [오답](mmlu-passage-first/hybrid/errors.csv) |
| `mmlu-query-expansion` | 42/50 · [정답률](mmlu-query-expansion/bm25/accuracy.csv) · [오답](mmlu-query-expansion/bm25/errors.csv) | 44/50 · [정답률](mmlu-query-expansion/faiss/accuracy.csv) · [오답](mmlu-query-expansion/faiss/errors.csv) | 45/50 · [정답률](mmlu-query-expansion/hybrid/accuracy.csv) · [오답](mmlu-query-expansion/hybrid/errors.csv) |
| `mmlu-passage-query-expansion` | 42/50 · [정답률](mmlu-passage-query-expansion/bm25/accuracy.csv) · [오답](mmlu-passage-query-expansion/bm25/errors.csv) | 44/50 · [정답률](mmlu-passage-query-expansion/faiss/accuracy.csv) · [오답](mmlu-passage-query-expansion/faiss/errors.csv) | 45/50 · [정답률](mmlu-passage-query-expansion/hybrid/accuracy.csv) · [오답](mmlu-passage-query-expansion/hybrid/errors.csv) |
| `(보류)prompt-few-shot` | 40/50 · [정답률](prompt-few-shot/bm25/accuracy.csv) · [오답](prompt-few-shot/bm25/errors.csv) | 41/50 · [정답률](prompt-few-shot/faiss/accuracy.csv) · [오답](prompt-few-shot/faiss/errors.csv) | 41/50 · [정답률](prompt-few-shot/hybrid/accuracy.csv) · [오답](prompt-few-shot/hybrid/errors.csv) |
| `(보류)dual-source-rerank` | 40/50 · [정답률](dual-source-rerank/bm25/accuracy.csv) · [오답](dual-source-rerank/bm25/errors.csv) | 41/50 · [정답률](dual-source-rerank/faiss/accuracy.csv) · [오답](dual-source-rerank/faiss/errors.csv) | 40/50 · [정답률](dual-source-rerank/hybrid/accuracy.csv) · [오답](dual-source-rerank/hybrid/errors.csv) |
| `(보류)concept-query-planner` | 41/50 · [정답률](concept-query-planner/bm25/accuracy.csv) · [오답](concept-query-planner/bm25/errors.csv) | 38/50 · [정답률](concept-query-planner/faiss/accuracy.csv) · [오답](concept-query-planner/faiss/errors.csv) | 39/50 · [정답률](concept-query-planner/hybrid/accuracy.csv) · [오답](concept-query-planner/hybrid/errors.csv) |
| `(보류)feat/rag-choice-prompt` | 38/50 · [정답률](feat-rag-choice-prompt/bm25/accuracy.csv) · [오답](feat-rag-choice-prompt/bm25/errors.csv) | 41/50 · [정답률](feat-rag-choice-prompt/faiss/accuracy.csv) · [오답](feat-rag-choice-prompt/faiss/errors.csv) | 40/50 · [정답률](feat-rag-choice-prompt/hybrid/accuracy.csv) · [오답](feat-rag-choice-prompt/hybrid/errors.csv) |
| `(보류)mmlu-calculation-first` | 41/50 · [정답률](mmlu-calculation-first/bm25/accuracy.csv) · [오답](mmlu-calculation-first/bm25/errors.csv) | 41/50 · [정답률](mmlu-calculation-first/faiss/accuracy.csv) · [오답](mmlu-calculation-first/faiss/errors.csv) | 42/50 · [정답률](mmlu-calculation-first/hybrid/accuracy.csv) · [오답](mmlu-calculation-first/hybrid/errors.csv) |
| `(보류)mmlu-evidence-filter` | 42/50 · [정답률](mmlu-evidence-filter/bm25/accuracy.csv) · [오답](mmlu-evidence-filter/bm25/errors.csv) | 41/50 · [정답률](mmlu-evidence-filter/faiss/accuracy.csv) · [오답](mmlu-evidence-filter/faiss/errors.csv) | 41/50 · [정답률](mmlu-evidence-filter/hybrid/accuracy.csv) · [오답](mmlu-evidence-filter/hybrid/errors.csv) |
| `(보류)mmlu-wiki-coverage` | 40/50 · [정답률](mmlu-wiki-coverage/bm25/accuracy.csv) · [오답](mmlu-wiki-coverage/bm25/errors.csv) | 42/50 · [정답률](mmlu-wiki-coverage/faiss/accuracy.csv) · [오답](mmlu-wiki-coverage/faiss/errors.csv) | 42/50 · [정답률](mmlu-wiki-coverage/hybrid/accuracy.csv) · [오답](mmlu-wiki-coverage/hybrid/errors.csv) |
| `feat/rag-baseline` | 28/50 · [정답률](feat-rag-baseline/bm25/accuracy.csv) · [오답](feat-rag-baseline/bm25/errors.csv) | 28/50 · [정답률](feat-rag-baseline/faiss/accuracy.csv) · [오답](feat-rag-baseline/faiss/errors.csv) | 29/50 · [정답률](feat-rag-baseline/hybrid/accuracy.csv) · [오답](feat-rag-baseline/hybrid/errors.csv) |
