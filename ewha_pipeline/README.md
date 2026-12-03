# 이화여대 학칙 RAG (학칙 파트)

이화여대 학칙(2017.8.16 개정) 객관식 문제를 푸는 코드입니다.
학칙 문서에서 관련 조항 5개를 찾아 Solar에게 함께 주고, Solar가 근거를 적은 뒤 답을 고르게 합니다.
LLM 호출은 문제당 1번입니다.

## 실행 방법

```bash
cd ewha_pipeline
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export UPSTAGE_API_KEY=...        # 또는 이 폴더에 .env 파일로 UPSTAGE_API_KEY=... 한 줄

python run.py data/samples_ewha12.csv outputs/samples12.csv
python eval.py outputs/samples12.csv data/samples_ewha12.csv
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

## 동작 순서

1. 질문 앞의 `QUESTIONn)`을 지웁니다.
2. 팀 검색기(`retriever/ewha_retriever.py`)의 hybrid 검색을 씁니다. BM25 상위 10개와 임베딩(solar-embedding-2) 검색 상위 10개를 RRF(k = 60)로 합쳐 순위를 냅니다.
3. 질문에 "2010학년도"처럼 연도가 있으면, 그 연도의 입학정원 표를 맨 앞에 놓고 다른 연도의 입학정원 표는 뺍니다. 이것이 연도 우선 검색입니다. 연도가 없는 질문은 2번 순위를 그대로 씁니다.
4. 상위 5개 chunk를 `[1]`~`[5]` 번호를 붙여 context로 만듭니다.
5. Solar(`solar-mini4-260922`, temperature 0, reasoning_effort "none", max_tokens 4096)에게 아래 형식으로 답하게 합니다.
   ```
   Evidence: 답을 정한 발췌 번호와 조항 제목
   풀이: 규정 내용 요약, 계산이 필요하면 계산
   질문 유형: 옳은/해당하는 것 또는 옳지 않은/해당하지 않는 것
   (A) 보기 | 근거 | 규정과 일치: O 또는 X
   ...
   Selected: (X) 고른 보기 | 이유
   [ANSWER]: (X)
   ```
6. 답은 `[ANSWER]` 줄에서 읽습니다. 이 줄이 빠졌으면 마지막 `Selected: (X)` 줄에서 읽고, 출력 CSV에는 `[ANSWER]: (X)` 줄을 덧붙여 저장합니다.

시스템 프롬프트 전문은 `ewha_rag/prompt.py`에 있습니다.
팀 회의에서 다듬은 프롬프트에 규칙 한 줄을 더한 것입니다. 더한 규칙은 "고른 답이 자기 풀이와 O/X 판정에 맞아야 한다(풀이에서 계산한 값과 보기가 일치해야 함)"입니다.

## 결과

평가 문항은 작년 이화여대 문항 25개와 올해 연습 문항 12개입니다. 작년 25번은 정답 표기가 잘못되어 있어 집계에서 뺐습니다(36문항).

| 설정 | 정답 수 |
|---|---|
| 팀 프롬프트 + hybrid 상위 5개 (이전 기준) | 108개 중 103개 (3회 실행 합계) |
| + 일관성 규칙만 | 108개 중 104개 |
| + 연도 우선 검색만 | 108개 중 105개 |
| **+ 둘 다 (이 저장소의 설정)** | **108개 중 106개** |

이 저장소 코드로 다시 한 번 돌렸을 때는 36개 중 34개를 맞혔습니다.
틀린 문항은 "재학 연한 초과로 제적당하지 않는 경우는?"이고, 연습 문항과 작년 문항에 같은 문제가 하나씩 있어 두 개로 셉니다.
이 문제는 이전 실행에서도 맞힐 때와 틀릴 때가 섞여 나왔습니다. 문항 수가 적어서 실행마다 1~2개씩 차이가 나니 정답 수만으로 비교하지 않는 것이 좋습니다.

아직 못 푼 문제는 다음과 같습니다.
- 학칙에 근거가 없는 문제(복수전공 관련)에서 Solar가 조항 제목을 지어내 인용합니다.
- 위의 재학 연한 문제에서 질문 유형을 잘못 판단해 모든 보기에 O를 붙이는 경우가 있습니다.
- 한 조항이 chunk 두 개로 나뉘어 있으면 인용 번호를 틀리게 적는 경우가 있습니다. 답에는 영향이 없었습니다.

## 폴더 구성

```
run.py                 CSV 입력 → 응답 CSV
eval.py                과제 채점 스크립트 (정확도 출력)
ewha_rag/
  pipeline.py          검색 + 연도 우선 선택 + Solar 호출 + 답 읽기
  prompt.py            시스템 프롬프트, max_tokens
  llm.py               Solar 클라이언트 (재시도, 문제당 호출 5회 제한)
  answers.py           [ANSWER] 태그 읽기, 보기 글자 목록
retriever/             팀 hybrid 검색기 (받은 그대로, 수정 없음)
  ewha_retriever.py    BM25 + FAISS + RRF
  ewha_bm25.py         BM25
  ewha.txt             학칙 PDF에서 만든 chunk 301개
  ewha_index/          FAISS 인덱스와 메타데이터
data/
  lastyear_ewha25.csv  작년 이화여대 문항 25개
  samples_ewha12.csv   올해 연습 문항 12개
```

`retriever/ewha_index`는 `ewha.txt`의 해시를 검사하므로, `ewha.txt`를 고치면 인덱스를 다시 만들어야 합니다.
