# 이화여대 학칙과 MMLU-Pro 객관식 문항을 위한 RAG 시스템

이 시스템은 문제와 보기를 읽고 답을 고르는 데 필요한 자료를 선택한다. 먼저 이화여대 학칙으로 답을 결정할 수 있는지 확인한다. 일반 지식 문항에서는 지문만으로 풀 수 있는지 검토한 뒤, 외부 근거가 필요할 때 영어 위키백과를 검색한다.

이화여대 학칙 12문항과 MMLU-Pro 13문항을 합친 25문항을 5회 평가한 결과, **평균 22.2문항을 맞혀 정확도 88.80%**를 기록했다.

## 전체 처리 흐름

```mermaid
flowchart TD
    I(["입력 CSV · 문제 본문과 전체 보기"]) --> P["분류용 학칙 검색 · 상위 3개 구절"]
    P --> R{"Grounded Router<br/>학칙으로 답을 결정할 수 있는가?"}
    R -->|EWHA| E["이화여대 학칙<br/>하이브리드 검색"]
    R -->|MMLU| S{"규칙 검사<br/>제시 자료나 계산 규칙이 있는가?"}
    S -->|예| V{"Solar의 지문 충분성 판단과<br/>인용문 검증을 모두 통과했는가?"}
    S -->|아니요| W["영어 위키백과 검색<br/>원본 검색어와 확장 검색어"]
    V -->|아니요| W
    V -->|예| D["위키 검색 생략<br/>지문과 문제 조건 사용"]
    W --> F["2단계 RRF<br/>위키 구절 최대 4개"]
    E --> A["해당 학년도 우선 반영<br/>학칙 구절 최대 4개"]
    A --> G["Solar Mini 4 · 답변 생성<br/>문제와 보기를 다시 읽고 답 선택"]
    D --> G
    F --> G
    G --> C["선택지 기호 검증<br/>필요시 한 번 재요청"]
    C --> O(["결과 CSV · 입력 순서대로 저장"])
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

분류에 쓰는 학칙 구절과 답변에 쓰는 구절은 역할이 다르다. 모든 문항에서 먼저 학칙을 최대 3개 구절까지 검색한다. 이후 EWHA 경로에서는 학칙을 다시 검색해 최대 4개 구절을 답변에 사용한다. MMLU 경로에서는 분류에 쓴 학칙을 답변에 전달하지 않는다.

## 실행 환경

Python 3.10 이상과 Upstage API 키가 필요하다. 검색용 문서와 인덱스는 저장소에 포함되어 있으므로 원본 자료를 내려받거나 임베딩을 다시 생성할 필요가 없다. 실행 중에는 모델 호출을 위해 인터넷 연결이 필요하다.

| 용도 | 모델 또는 패키지 |
| --- | --- |
| 문항 분류, 지문 판단, 검색어 확장, 답변 생성 | `solar-mini4-260922` |
| 검색어 임베딩 | `solar-embedding-2-query` |
| 인덱스 구축에 사용한 문서 임베딩 | `solar-embedding-2-passage` |
| Python 패키지 | `faiss-cpu`, `numpy`, `openai`, `pandas`, `rank-bm25` |

[의존성 목록](ewha/ewha_pipeline/requirements.txt)에는 패키지 버전이 고정되어 있지 않다. 평가 당시의 정확한 버전은 저장소에 기록되어 있지 않다. 현재 환경은 `python --version`과 `python -m pip freeze`로 확인할 수 있다.

## 실행 방법

모든 명령은 최상위 [run.py](run.py)가 있는 폴더에서 실행한다.

### 1. 패키지 설치

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
```

### 2. API 키 설정

`run.py`와 같은 폴더에 `.env` 파일을 만들고 아래 예시의 `your_api_key_here`를 발급받은 키로 바꾼다.

```dotenv
UPSTAGE_API_KEY=your_api_key_here
```

Windows PowerShell에서는 현재 터미널의 환경 변수로도 설정할 수 있다.

```powershell
$env:UPSTAGE_API_KEY = "your_api_key_here"
```

환경 변수와 `.env`를 모두 설정하면 환경 변수를 먼저 사용한다. `Set UPSTAGE_API_KEY environment variable` 오류가 발생하면 현재 실행 위치와 파일명이 `.env.txt`로 저장되지 않았는지 확인한다. **API 키와 `.env` 파일은 Git과 제출용 ZIP에서 제외한다.**

### 3. 입력 CSV 준비

최상위 폴더에 `data` 폴더를 만들고 수업에서 제공한 CSV를 `data/test_samples.csv`로 저장한다. 파일 인코딩은 UTF-8을 사용한다. 문제와 보기가 여러 줄에 걸쳐 있거나 쉼표가 포함되어 있으면 해당 필드 전체를 큰따옴표로 감싼다.

| 열 이름 | 필수 여부 | 내용 |
| --- | --- | --- |
| `prompts` | 필수 | 문제 본문과 전체 보기 |
| `question_id` | 선택 | 문항 식별자. 없거나 비어 있으면 입력 순서에 따라 `row-0001`, `row-0002` 등으로 부여 |
| `answers` | 선택 | 채점용 정답. 답변을 생성할 때는 사용하지 않음 |

### 4. 통합 실행

```sh
python run.py --input data/test_samples.csv --output results/responses.csv
```

기본 경로를 그대로 사용하면 `python run.py`만 입력해도 된다. 프로그램이 결과 폴더를 자동으로 만들고 모든 문항을 처리한 뒤 최종 CSV를 저장한다.

## 출력 파일

`results/responses.csv`에는 입력 순서대로 `question_id`와 `responses` 두 열이 저장된다. 답변에 설명이 포함될 수 있으며, 마지막 줄에는 `[ANSWER]: (B)`와 같이 선택한 보기의 기호가 표시된다.

| `results/` 내 추가 파일 | 기록 내용 |
| --- | --- |
| `responses.calls.jsonl` | 문항별 언어 모델 호출 기록 |
| `responses.details.jsonl` | 분류 결과, 검색 근거, 답변 처리 상태 |
| `responses.review.csv` | 문항별 예측, 정답, 채점 결과 |
| `responses.errors.csv` | 채점한 문항 중 틀린 문항 |
| `responses.summary.csv` | 전체 문항 수, 채점 수, 정답 수, 오답 수, 정확도 |

정답이 없거나 형식을 인식할 수 없는 문항은 `ungraded`로 표시하고 정확도 계산에서 제외한다. 채점 가능한 문항이 하나도 없으면 정확도는 빈칸으로 남는다.

## 문항 분류와 근거 판단

[통합 파이프라인](pipeline/rag.py)의 Grounded Router는 문제 본문, 전체 보기, 검색한 학칙 구절을 함께 읽고 풀이 경로를 선택한다. 분류 응답이 지정된 두 값과 일치하지 않으면 기본 경로인 EWHA를 사용한다.

- **EWHA** 경로에서는 학칙을 검색한 뒤 문항이 특정 학년도를 명시하면 해당 연도의 입학정원표를 우선한다.
- **MMLU** 경로에서는 정규표현식으로 제시 자료의 단서가 있는지, 또는 숫자가 두 개 이상이고 계산 규칙을 나타내는 표현이 있는지 확인한다. 어느 조건에도 해당하지 않으면 곧바로 위키백과를 검색한다.

규칙 검사를 통과한 문항에 한해 Solar가 지문만으로 답을 결정할 수 있는지 판단한다. 모델이 `PASSAGE`를 반환하고 인용문이 아래 조건을 모두 충족할 때만 위키백과 검색을 생략한다.

1. 인용문이 다섯 단어 이상이다.
2. 인용문이 물음표로 끝나지 않는다.
3. 공백을 정리한 인용문이 문제 본문에 그대로 존재한다.

## 검색 전략

학칙과 위키백과 모두 단어 일치를 활용하는 BM25 검색과 의미 유사도를 활용하는 FAISS 벡터 검색을 결합한다. [위키백과 검색기](mmlu/retriever.py)는 순위 기반 결합 방식인 RRF(Reciprocal Rank Fusion)를 두 단계로 적용한다.

1. **검색 방식별 순위 결합** — 각 검색어에 대해 BM25와 FAISS가 반환한 순위를 합친다. 각 구절이 순위 목록에 등장할 때마다 `1 / (60 + 순위)`를 더한다.
2. **검색어별 순위 결합** — 문제 본문에서 만든 원본 검색어와 Solar가 생성한 확장 검색어의 결과를 구절 ID 기준으로 합쳐 상위 4개까지 선택한다. 확장 검색어를 얻지 못하면 원본 검색 결과를 사용한다.

## 답변 생성과 검증

답변 생성 프롬프트에는 최종 선택 전에 문제와 보기를 다시 읽으라는 지시가 포함된다. MMLU 문항에서는 정의, 예외, 시점처럼 보기를 구분하는 데 필요한 근거를 우선한다. 검색 구절에 적절한 근거가 없으면 지문, 계산 조건, 관련 배경지식을 활용한다.

문항당 채팅 모델 호출은 최대 5회이며 임베딩 요청은 별도로 처리한다. 답변에서 추출한 기호가 실제 보기에 없거나 기호를 추출하지 못하면 남은 호출 횟수 안에서 한 번 더 요청한다. 끝까지 유효한 답을 얻지 못하면 첫 번째 보기를 선택하고 상세 기록에 `answer_fallback: true`를 남긴다.

## 검색 자료와 출처

- **이화여대 학칙** — 수업에서 제공한 PDF를 전처리한 [학칙 구절](ewha/ewha_pipeline/retriever/ewha.txt)과 [FAISS 인덱스 및 메타데이터](ewha/ewha_pipeline/retriever/ewha_index/)를 사용한다. PDF 전처리 절차는 [학칙 문서](ewha/README.md)에 정리했다.
- **영어 위키백과** — MediaWiki Action API로 수집한 문서 85편을 2,022개 구절로 나눈 [보강 인덱스](mmlu/wiki_index/supplemental_build/)를 사용한다. 최초 69편의 출처, 판본, 수집일은 [위키 원본 ZIP](https://drive.google.com/file/d/1JiDWu5nz8xUmMNnmDphSVVre56GreDXj/view?usp=drivesdk)의 `base/sources.json`과 `additional/manifest.json`에서 확인할 수 있다. 이후 16편에서 155개 구절을 추가했다. 추가 문서의 [API 응답 원본](mmlu/wiki_index/supplemental_sources/)과 [출처 목록](mmlu/wiki_index/supplemental_sources/manifest.json)은 저장소에 포함되어 있다.

평가 문항과 정답은 검색 자료에서 제외했다. 이전 학기 평가 자료는 개발 과정에서 설정별 성능을 비교할 때 사용했다.

## 평가 결과

학칙 12문항, MMLU-Pro 13문항, 두 영역을 합친 25문항에 대한 5회 평가 결과다. 정답 수, 오답 수, 소요 시간은 각 그룹의 회차당 평균이다.

| 구분 | 문항 수 | 평균 정답 수 | 평균 오답 수 | 평균 정확도 | 평균 소요 시간 |
| --- | ---: | ---: | ---: | ---: | ---: |
| EWHA | 12 | 12.0 | 0.0 | 100.00% | 32.43초 |
| MMLU-Pro | 13 | 10.2 | 2.8 | 78.46% | 24.49초 |
| **통합** | **25** | **22.2** | **2.8** | **88.80%** | **56.31초** |

### 회차별 정확도

| 회차 | EWHA | MMLU-Pro | 통합 |
| --- | ---: | ---: | ---: |
| 1회 | 100.00% | 76.92% | 88.00% |
| 2회 | 100.00% | 84.62% | 92.00% |
| 3회 | 100.00% | 84.62% | 92.00% |
| 4회 | 100.00% | 69.23% | 88.00% |
| 5회 | 100.00% | 76.92% | 84.00% |
| **평균** | **100.00%** | **78.46%** | **88.80%** |

통합 열은 평가표에 기록된 값을 그대로 사용했다. 영역별 정답 수를 합산하면 4회는 84%, 5회는 88%로 통합 열과 순서가 다르다. 두 방식 모두 5회 평균은 88.80%이며, 회차별 차이의 원인은 원본 실행 기록으로 확인해야 한다.

## 평가 재현 방법

`run.py`는 실행할 때마다 입력 CSV를 한 번 처리한다. 통합 평가를 반복하려면 정답이 포함된 동일한 25문항 CSV를 사용하고 `--output` 경로를 `results/run1.csv`부터 `results/run5.csv`까지 다르게 지정한다. 이렇게 하면 각 회차의 요약과 로그가 별도로 저장된다.

각 `.summary.csv`의 `graded`가 25인지 확인한 뒤 `accuracy_pct`의 평균을 구한다. 영역별 성능을 따로 측정하려면 학칙 12문항과 MMLU-Pro 13문항을 각각 별도 CSV로 실행한다. 전체 소요 시간과 5회 평균은 프로그램이 자동으로 집계하지 않으므로 실행 시작부터 종료까지의 시간을 별도로 측정한다. API 응답에 따라 결과와 소요 시간이 달라질 수 있다.
