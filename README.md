# Fall-2026-NLP-RAG
[26-2] NLP Team Project

| 폴더 | 내용 |
|---|---|
| [`ewha/`](ewha/) | 이화여대 학칙 파트: PDF 전처리, 학칙 RAG 파이프라인 |
| [`mmlu/`](mmlu/) | 일반 문항 검색기와 팀 위키 인덱스 |
| [`pipeline/`](pipeline/) | 이 브랜치의 질문 분류, 검색과 답변 생성 |

## 혼합 문항 공통 실행

기본 입력은 로컬 `data/testset.csv`다. 별도 평가 파일은 `--input`으로 지정한다.

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
python run.py --input data/testset.csv --output responses.csv --source ewha
```

`UPSTAGE_API_KEY`를 환경변수 또는 로컬 `.env`에 설정한다. `--source wiki`는
팀 MMLU 검색기와 확장 인덱스 `mmlu/wiki_index/expanded_build`를 사용한다. `--wiki-method`로
`bm25`, `faiss`, `hybrid`(기본값)를 선택하고 `--wiki-query-mode full`로 검색어에
선택지를 포함할 수 있다. 답변 생성에는 항상 전체 선택지를 전달한다. 출력 CSV 옆에
호출 내역과 사용한 지문을 각각 `.calls.jsonl`, `.details.jsonl`로 기록한다.

`mmlu/`의 검색기와 `mmlu/wiki_index/`는 팀 MMLU 프로젝트에서 가져왔다. 문서 URL과
수집 날짜는 `mmlu/wiki_index/full_build/chunks.jsonl`에 있다. 과제 제출에는 실제 사용한
위키 수집 원본도 필요하다. 팀의 원본 파일을 공유 폴더에 업로드한 뒤 README에
열람 및 다운로드 링크를 추가한다.

## EWHA·MMLU 자동 분류

`python run.py --input data/testset.csv --output routing.csv`

Solar가 문제와 선택지를 바탕으로 학칙 또는 위키 경로를 고른다. 분류 출력이 유효하지
않으면 `--source`를 사용한다. 상세 로그에 분류 결과와 대체 경로 사용 여부를 남긴다.

`--route-recheck`를 켜면 분류를 출력하기 전에 대학 고유 규정이 필요한지 한 번 재검토한다. 모든 조건의 분류 출력은 EWHA 또는 MMLU 한 단어다. 같은 문항에서 옵션 사용 전후를 비교할 수 있다.

### 결과 CSV

기본 출력 폴더는 저장소 루트의 `results/`다. `--output`을 지정하면 지정한 경로 옆에 결과표와 로그를 저장한다.

| 파일 | 내용 |
|---|---|
| `responses.csv` | 과제 제출용 `question_id,responses` |
| `responses.summary.csv` | 채점 문항 수, 정답 수, 오답 수, 정답률 |
| `responses.review.csv` | 문항별 모델 선택지와 정답 선택지의 번호·본문, 분류 결과 및 첫 출처 |
| `responses.errors.csv` | 오답만 모은 표 |

입력에 `answers` 열이 없으면 문항을 미채점으로 표시한다.

## 위키 수집 보강과 답변 전 재확인

법학·심리학·경영학·철학·역사 분야의 기초 위키 문서 30편을 추가했다.
기존 39편의 지문과 임베딩은 유지했고, 신규 277개 지문만 임베딩한 뒤 BM25를
합친 코퍼스에서 다시 만들었다. 수집 원본과 API URL·수집 시각·문서 판본은
`mmlu/wiki_index/coverage_sources/manifest.json`과 같은 폴더에 있다.

```sh
python run.py --output results/expanded.csv
python run.py --answer-reread --output results/expanded-reread.csv
python run.py --wiki-max-per-title 2 --output results/expanded-diverse.csv
python run.py --wiki-index-dir mmlu/wiki_index/full_build --output results/original.csv
```

`--answer-reread`는 답변 생성 프롬프트에서 문항과 전체 보기를 다시 읽고
부정 표현·예외·범위를 점검하도록 한다. 이 옵션은 모델 호출을 추가하지 않는다.

원본을 재사용해 인덱스를 다시 만들려면 `UPSTAGE_API_KEY`를 설정한 뒤
`python mmlu/wiki_index/expand_corpus.py --use-archive --output-dir <새 폴더>`를 실행한다.
수집된 Wikipedia 기사 텍스트는 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)에
따르며, 저자 이력과 판본은 매니페스트의 개별 판본 링크에서 확인할 수 있다.

`--wiki-max-per-title 2`는 같은 문서에서 두 구절까지만 우선 선택한다. 후보가 부족할 때만 보류한 구절로 채운다.

## MMLU 쿼리 확장

이 브랜치는 `mmlu-passage-first`의 지문 판단을 `mmlu-query-expansion`에 연결한다.
MMLU는 문항에 명시된 자료 또는 수치와 계산 규칙이 있고, 모델이 결정적 근거를 본문에서
직접 인용해 확인한 경우에만 `PASSAGE`로 처리한다. 그 외에는 기본적으로 `SEARCH`로
보내고, 확장 위키에서 원래 문항 검색과 쿼리 확장을 실행한다.
Solar가 보기를 가르는 개념, 동의어, 전문 용어를 영어 검색 구문 2~3개로 제안하면
그 구문으로 같은 위키 인덱스를 다시 검색한다. 두 검색 각각의 상위 4개를 RRF로
합치고 구절 ID 중복을 제거해 최종 근거 4개만 전달한다. 확장 문구 형식이 유효하지
않으면 원래 검색 결과를 사용한다. EWHA 검색은 기존 방식과 같다. 이 브랜치의 기본값은 쿼리 확장과 답변 전 재독을 모두 켠 조건이다.

```sh
python run.py --output results/responses.csv
python run.py --no-query-expansion --output results/passage-only.csv
python run.py --no-passage-first --output results/query-expansion-only.csv
```

상세 로그에서 `mmlu_decision`, `wiki_searched`, `expanded_query`, `original_passage_ids`, `expanded_passage_ids`와
최종 근거를 확인할 수 있다. 문항당 답변 프롬프트와 위키 코퍼스를 고정하고
검색을 한 번 더 실행해 후보를 통합하는 효과를 비교한다.

### 50문항 비교

| 조건 | 전체 | EWHA | MMLU | 확장 검색 | 답안 형식 오류 |
|---|---:|---:|---:|---:|---:|
| 확장 위키 + 원래 검색어 + 재독 | 42/50 (84%) | 24/25 | 18/25 | 0 | 0 |
| 확장 위키 + 원래 검색어와 확장 검색어 + 재독 | 45/50 (90%) | 24/25 | 21/25 | 24 | 0 |

같은 확장 인덱스와 답변 프롬프트를 사용했다. 34·40·41·45·46번을 새로 맞혔고,
38·39번은 정답에서 오답으로 바뀌었다. 한 문항이 EWHA로 분류되어 일반 문항
25개 중 24개에서 쿼리 확장이 실행됐다.

### 지문 우선과 쿼리 확장을 연결한 결과

| 방식 | 전체 | EWHA | MMLU | 쿼리 확장 |
|---|---:|---:|---:|---:|
| 지문 우선 | 44/50 (88%) | 24/25 | 20/25 | 0문항 |
| 쿼리 확장 | 45/50 (90%) | 24/25 | 21/25 | 24문항 |
| 완화된 지문 기준 + 조건부 쿼리 확장 | 44/50 (88%) | 24/25 | 20/25 | 1문항 |
| 엄격한 지문 기준 + 원래 검색어 | 43/50 (86%) | 24/25 | 19/25 | 0문항 |
| **엄격한 지문 기준 + 조건부 쿼리 확장 (기본값)** | **45/50 (90%)** | **24/25** | **21/25** | **22문항** |

엄격한 기준에서는 41·44번을 본문 근거로 풀고, 나머지 MMLU 경로의 22문항에서
쿼리 확장을 실행했다. MMLU인 32번은 최초 분류에서 EWHA로 보내졌다. 전체 점수는
MMLU 경로에서 항상 쿼리 확장을 수행한 실험과 같았고, 확장 검색 두 번을 줄였다.
