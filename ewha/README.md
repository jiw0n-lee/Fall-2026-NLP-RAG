# 이화여대 학칙 파트

이화여대 학칙(2017.8.16 개정) 객관식 문제를 푸는 코드입니다.
학칙 PDF를 조항 단위 구절로 나누고(`preprocessing/`), 문제마다 관련 구절 5개를 찾아 Solar에게 함께 주어 답을 고르게 합니다(`ewha_pipeline/`).
LLM 호출은 문제당 1번입니다.

## 최종 파이프라인 요약

1. **검색 전 (Query)**: 문제 앞의 `QUESTIONn)`만 지우고, 보기 (A)~(D)까지 포함한 문제 전체를 검색어로 씁니다.
2. **검색 후 (Retrieval)**: BM25 상위 10개와 solar-embedding(FAISS) 상위 10개를 RRF(k=60)로 합칩니다. 질문에 "2017학년도"처럼 연도가 있으면 그 연도의 입학정원 표를 맨 앞에 두고 다른 연도의 입학정원 표는 뺍니다. 그다음 상위 5개를 발췌문으로 씁니다.
3. **생성 (Answer)**: Solar Mini를 한 번만 호출합니다(T=0, reasoning_effort none, max_tokens 4096). 검증이나 수정 단계는 없고, 프롬프트는 한국어 4단계 프롬프트입니다. 답은 `[ANSWER]: (X)` 태그에서 읽습니다.

라우터(학칙 / MMLU 분류)는 팀 통합 코드에서 붙이며, 라우터를 포함하면 문제당 LLM 호출은 2번입니다.

## 1. PDF 전처리 (`preprocessing/`)

학칙 PDF에서 본문을 추출하고, 입학정원표와 학위표의 행·열 관계를 복원합니다. 본문은 조항 단위로 묶고, 긴 구절은 600자를 기준으로 줄 경계에서 나눕니다. 앞뒤 조각은 최대 약 100자까지 줄 단위로 겹치며, 긴 표를 나눈 조각에는 표 제목을 반복합니다. 부칙과 개정·신설·삭제 표시는 유지합니다.

수업에서 제공한 `ewha.pdf`를 이 `ewha/` 폴더에 둔 다음 실행합니다. 전처리에는 PyMuPDF가 필요합니다.

```bash
cd ewha
python -m pip install pymupdf
mkdir -p data
python -m preprocessing.build_passages
```

`data/ewha.txt`, `data/ewha.jsonl`, `data/ewha.csv`에 같은 301개 구절을 저장합니다. 각 구절에는 ID, 조항명, 분할 순서, 원본 페이지, 장 제목을 포함한 본문이 들어갑니다. 파이프라인은 이 구절을 `ewha_pipeline/retriever/ewha.txt`로 씁니다.

## 2. 문제 풀이 (`ewha_pipeline/`)

### 실행 방법

```bash
cd ewha/ewha_pipeline
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export UPSTAGE_API_KEY=...        # 또는 이 폴더에 .env 파일로 UPSTAGE_API_KEY=... 한 줄

python run.py data/lastyear_ewha25.csv outputs/lastyear25.csv
python eval.py outputs/lastyear25.csv data/lastyear_ewha25.csv
```

- 입력 CSV에는 `prompts` 열이 있어야 합니다. 과제 제출 형식과 같습니다.
- 출력 CSV의 `responses` 열에는 Solar의 응답 전체가 들어가고, 마지막 줄은 `[ANSWER]: (X)`입니다.
- 같은 이름에 `_detail.jsonl`이 붙은 파일도 함께 생깁니다. 문항별로 고른 답, 검색된 chunk id, Solar에게 준 context가 들어 있습니다.
- Solar 호출 기록은 `logs/calls.jsonl`에 쌓입니다.

코드 안에서 한 문제만 풀 때는 다음처럼 씁니다.

```python
from ewha_rag.pipeline import solve
r = solve("휴학은 학기 개시일로부터 며칠 이내에 신청해야 하나요?\n(A) 30일\n(B) 45일\n(C) 60일\n(D) 90일")
r["answer"], r["response"]
```

### 동작 순서

1. 질문 앞의 `QUESTIONn)`을 지웁니다.
2. 팀 검색기(`retriever/ewha_retriever.py`)의 hybrid 검색을 씁니다. BM25 상위 10개와 임베딩(solar-embedding-2) 검색 상위 10개를 RRF(k = 60)로 합쳐 순위를 냅니다.
3. 질문에 "2017학년도"처럼 연도가 있으면, 그 연도의 입학정원 표를 맨 앞에 놓고 다른 연도의 입학정원 표는 뺍니다. 이것이 연도 우선 검색입니다. 연도가 없는 질문이나, 학칙에 입학정원 표가 없는 연도(표는 2014~2019학년도만 있음)를 묻는 질문은 2번 순위를 그대로 씁니다.
4. 상위 5개 chunk를 `[1]`~`[5]` 번호를 붙여 context로 만듭니다.
5. Solar(`solar-mini4-260922`, temperature 0, reasoning_effort "none", max_tokens 4096)를 **한 번만** 호출합니다. 검증이나 수정 단계는 없습니다.
   user 메시지는 `Excerpts:\n{발췌문}\n\nQuestion:\n{문제}`이고, 시스템 프롬프트는 아래 한국어 프롬프트입니다.
   ```
   당신은 이화여자대학교 학칙에 대한 객관식 문제를 푸는 사람입니다.
   문제와 함께 주어진 학칙 발췌문 [1], [2], ...를 근거로 답하세요.

   다음 순서로 짧게 쓰세요.
   1. 묻는 것: 문제가 무엇을 고르라는지 한 줄로 다시 쓰세요. 특히 학칙에 맞는 보기를 고르는지, 학칙에 맞지 않거나
      해당하지 않는 보기를 고르는지 분명히 쓰세요.
   2. 근거 조항: 답을 정하는 발췌문의 문장을 발췌문 번호, 조항과 함께 그대로 인용하세요. 계산이 필요하면 여기서 하세요.
   3. 보기 검토: 보기마다 한 줄씩, 학칙상 맞는지와 그 이유를 쓰세요.
   4. 선택: 1에서 정한 기준에 맞는 보기를 고르세요.

   발췌문에 필요한 내용이 없으면 일반적인 대학 학칙 지식으로 판단하고 그렇다고 밝히세요.
   마지막 줄은 정확히 다음 형식이어야 합니다: [ANSWER]: (문제에 적힌 보기 알파벳)
   ```
6. 답은 `[ANSWER]: (X)` 줄에서 읽습니다. 이 줄이 두 번 나오거나 형식이 어긋나면 마지막 `[ANSWER]` 태그에서 읽고, 태그가 없으면 마지막 `선택: (X)` 줄에서 읽습니다. 이렇게 읽은 경우 출력 CSV에 `[ANSWER]: (X)` 줄을 덧붙여 eval.py가 같은 답을 읽게 합니다.

시스템 프롬프트는 `ewha_rag/prompt.py`에 있습니다. 처음에는 영어 프롬프트(팀 회의에서 다듬은 v5에 "선택은 풀이·판정과 일치해야 한다" 규칙을 더한 것)를 썼고, 같은 단계를 한국어로 다시 쓴 이 프롬프트로 바꿨습니다.

## 결과

평가는 작년 이화여대 학칙 문항 25개로 합니다. 올해 연습 문항 12개는 모두 작년 문항에 들어 있어 따로 세지 않습니다.
작년 25번은 정답 표기가 잘못되어 있어(보기 중 맞는 답이 없음) 빼고 24문항으로 셉니다. 각 설정을 3번씩 돌린 합계입니다.
프롬프트 비교(2026-12-05)는 검색 결과를 고정하고 프롬프트만 바꿔 돌렸습니다.

| 프롬프트 | 정답 수 (72개 중) |
|---|---|
| 영어 v5 + 일관성 규칙 (이전 설정) | 70 |
| **한국어 4단계 (이 저장소의 설정)** | **72** (같은 발췌문으로 9번 돌려 216/216) |

차이는 "재학 연한 초과로 제적당하지 않는 경우는?"(Q20) 한 문제에서 났습니다. 영어 프롬프트는 이 문제를 3번 중 1~2번 틀렸고, 한국어 프롬프트는 매번 "휴학기간은 재학연한에 산입하지 아니한다"(제24조 ⑥)를 찾아 맞혔습니다.

이 저장소 코드로 2026-12-07에 다시 3번 돌렸을 때는 **68/72**(22 / 23 / 23)였습니다. 발췌문은 실험 때와 같았지만 Solar의 답이 달라졌습니다.
- Q8(복수전공 신청 자격): 3번 모두 틀렸습니다. 학칙에 근거 조항이 없는 문제여서, 한 번은 "판단할 수 없다"며 답을 고르지 않았고 두 번은 (A)를 골랐습니다.
- Q20(재학 연한): 3번 중 1번 틀렸습니다.

문항 수가 적어서 정답 수 차이 1~4개는 실행마다 생기는 차이 범위입니다.

연도 우선 검색(3번)은 평가 점수에는 영향이 없습니다. 평가 문항 중 연도가 들어간 입학정원 문제는 이미 맞히던 문제와 평가에서 뺀 25번뿐입니다. 실제 시험에 다른 연도의 입학정원 문제가 나오면 엉뚱한 연도의 표를 근거로 쓰지 않게 하려고 넣었습니다.

## 폴더 구성

```
preprocessing/           학칙 PDF → 구절 301개
  pdf_parse.py           PDF 본문·표 추출 (표의 행·열 복원)
  ewha.py                조항 단위 분할, 600자/100자 겹침
  build_passages.py      data/ewha.{txt,jsonl,csv} 저장
ewha_pipeline/
  run.py                 CSV 입력 → 응답 CSV
  eval.py                과제 채점 스크립트 (정확도 출력)
  ewha_rag/
    pipeline.py          검색 + 연도 우선 선택 + Solar 호출 + 답 읽기
    prompt.py            시스템 프롬프트(한국어), max_tokens
    llm.py               Solar 클라이언트 (재시도, 문제당 호출 5회 제한)
    answers.py           [ANSWER] 태그 읽기, 보기 글자 목록
  retriever/             팀 hybrid 검색기 (받은 그대로, 수정 없음)
    ewha_retriever.py    BM25 + FAISS + RRF
    ewha_bm25.py         BM25
    ewha.txt             학칙 PDF에서 만든 chunk 301개
    ewha_index/          FAISS 인덱스와 메타데이터
  data/
    lastyear_ewha25.csv  작년 이화여대 문항 25개
    samples_ewha12.csv   올해 연습 문항 12개 (작년 문항과 겹침, 제출 형식 확인용)
```

`ewha_pipeline/retriever/ewha_index`는 `ewha.txt`의 해시를 검사하므로, `ewha.txt`를 고치면 인덱스를 다시 만들어야 합니다.
