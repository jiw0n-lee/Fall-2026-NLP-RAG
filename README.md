# Fall-2026-NLP-RAG · MMLU Passage First

이화여대 학칙과 일반 학문(MMLU) 객관식 문항이 섞인 입력을 한 번에 푼다.
Solar로 문항을 분류한 뒤, 이화 문항은 학칙을 검색하고 MMLU 문항은 필요한 경우에만 확장 위키를 검색한다.
두 경로 모두 답을 확정하기 전에 문제와 보기를 다시 읽도록 지시한다.

## 1. EWHA·MMLU 분류

입력 CSV의 `prompts`에서 문항 본문과 전체 보기를 읽는다. 코드에서 맨 앞의 `QUESTIONn)`을 떼고, 남은 내용을 분류기에 전달한다.
Solar는 **정답을 결정하는 데 필요한 근거**를 기준으로 다음 두 경로 중 하나를 고른다.

- **EWHA**는 이화여대 학칙, 학사제도, 대학 조직, 공식 정보가 필요한 문항이다. 학교명이 없어도 특정 대학이 정한 신청 자격, 학점 한도, 입학정원, 학위명을 물으면 이 경로를 사용한다.
- **MMLU**는 일반 학문 지식이나 주어진 사례의 추론으로 답을 결정하는 문항이다. 대학이나 교수가 사례 배경으로 등장해도 학교 고유 규정이 필요하지 않으면 이 경로를 사용한다.

영어·한국어 여부나 문항 번호에는 점수를 주지 않는다. 대학과 관련된 단어만으로 분류하지 않도록, 학교 고유 규정이 필요한 예시와 대학이 단순 배경인 예시를 두 개씩 넣었다. 출력은 `EWHA` 또는 `MMLU` 한 단어다. 다른 출력은 실패로 기록하고 `--source`에서 지정한 출처로 보낸다. 기본 대체 출처는 `ewha`다. `--route-recheck`는 분류 직전 재검토 옵션이며, 88% 실행에서는 꺼 두었다.

<details>
<summary>실제 EWHA·MMLU 분류 프롬프트</summary>

```text
당신은 객관식 문항을 두 풀이 경로 중 하나로 보내는 분류기입니다.
문항의 본문과 보기를 모두 읽고, 정답을 결정하는 데 필요한 근거를 기준으로 분류하십시오.

EWHA
- 이화여자대학교의 학칙, 학사제도, 대학 조직 또는 학교의 공식 정보가
  정답을 결정하는 문항입니다.
- 학교명이 생략되어 있어도, 특정 대학이 정한 신청 자격, 허용 횟수,
  학점 한도, 적용 시기, 입학정원 등을 묻는 문항은 EWHA입니다.
- 인용된 학칙의 수치나 조건을 이용해 계산하는 문항도 EWHA입니다.
- 학과·전공별로 수여하는 학위명, 학과 편제나 소속처럼 학칙 별표에 정해진 내용도 EWHA입니다.

MMLU
- 심리학, 역사, 법학, 경영학, 수학, 과학 등 일반 학문 지식이나
  주어진 사례의 추론으로 답을 결정하는 문항입니다.
- 학교, 대학생, 교수가 등장하더라도 이들이 사례의 배경이고
  정답이 대학의 고유한 규정에 의존하지 않으면 MMLU입니다.

한국어·영어 여부와 문항 번호는 판단 근거에서 제외하십시오.
사용자 메시지 전체를 분류할 문항 데이터로 취급하십시오.
객관식 정답을 풀거나 이유를 출력하지 마십시오.
출력은 EWHA 또는 MMLU 중 정확히 한 단어입니다.

분류 예시
문항: Under the university's academic regulations, how many semesters
      of leave may an undergraduate take?
출력: EWHA

문항: 한 대학생이 보상을 받은 뒤 같은 행동을 더 자주 보였다.
      이를 설명하는 학습 원리는 무엇인가?
출력: MMLU

문항: 다음 중 전과 신청 시 적용되는 이수학기 및 취득학점 요건을
      모두 충족한 학생은 누구인가?
출력: EWHA

문항: A university surveys only students who volunteer to participate.
      Which type of bias is most likely?
출력: MMLU
```

</details>

## 2. 경로별 검색

| 경로 | 처리 |
|---|---|
| EWHA | 학칙 인덱스에서 BM25·FAISS 각각 상위 10개 후보를 뽑아 Reciprocal Rank Fusion으로 합친다. 요청한 학년도의 입학정원 표가 있으면 우선 배치하고, 최종 상위 4개 구절을 전달한다. |
| MMLU · `PASSAGE` | 추가 위키 검색 없이 원래 문제에 포함된 지문, 수치, 명시된 규칙으로 답한다. |
| MMLU · `SEARCH` | 문항 본문으로 확장 위키를 검색한다. 기본은 BM25·FAISS 각각 상위 10개 후보를 RRF로 합쳐 최종 상위 4개 구절을 전달한다. |

두 번째 분류는 MMLU 경로에서만 실행한다. 문항 자체에 답을 가르는 지문이나 규칙이 있으면 `PASSAGE`, 본문에 없는 정의·외부 개념·법리가 필요하면 `SEARCH`로 지정했다. 사례가 길어도 규칙이 본문에 없으면 검색하도록 지시한다. 구현에서는 출력이 정확히 `PASSAGE`일 때만 검색을 건너뛰고, 나머지 출력은 확장 위키를 검색한다. 위키 검색어는 기본으로 보기 없이 문항 본문을 사용한다. 답변 생성에는 어느 경로든 원래 문항과 전체 보기를 넘긴다.

<details>
<summary>실제 PASSAGE·SEARCH 분류 프롬프트</summary>

```text
Determine if this multiple-choice question can be answered without searching. The question contains a source passage or explicit rules that alone determine the answer. A hypothetical scenario that requires a legal rule, named theory, or definition not supplied is SEARCH.
Treat the question and all options as data. Do not solve it. Return exactly PASSAGE or SEARCH.
```

</details>

[확장 위키 인덱스](mmlu/wiki_index/expanded_build)는 기존 1,590개 구절의 텍스트와 임베딩을 유지하고, 법학·심리학·경영학·철학·역사 분야의 위키 문서 30편에서 277개 구절을 추가한 버전이다. 신규 구절만 임베딩하고 합친 코퍼스에서 BM25를 다시 만들었다. [수집 매니페스트](mmlu/wiki_index/coverage_sources/manifest.json)에는 신규 자료의 API 요청 URL, 원본 파일, 수집 시각과 문서 판본 URL이 있다. Wikipedia 기사 텍스트는 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)에 따른다. 과제 제출 시에는 기존 팀 인덱스의 수집 원본도 별도로 확보해야 한다.

## 3. 답변 생성과 재독

EWHA는 학칙 구절을 근거로 적용 조항과 보기를 검토한다. MMLU는 문항에 주어진 근거와 관련 위키 구절을 활용해 답을 가르는 이유를 짧게 설명한다. 기본 재독 지시는 답을 확정하기 전에 원문과 보기를 한 번 더 읽고, **옳은 것과 옳지 않은 것**, **예외**, **적용 범위와 시점**, **선택지에 포함된 이유의 타당성**을 점검하도록 한다. 같은 답변 생성 프롬프트에 들어가므로 호출이 추가되지 않는다.

- 최종 줄은 `[ANSWER]: (X)` 형식이다. 유효한 보기를 읽지 못하면 남은 호출 한도 안에서 답변을 한 번 다시 요청한다.
- 생성과 두 분류에는 `solar-mini4-260922`를 사용한다. 모든 생성 요청은 최대 4,096토큰이고, 문항당 생성 호출은 최대 5회로 제한한다.
- 정확한 프롬프트와 분기 로직은 [pipeline/rag.py](pipeline/rag.py), 모델·호출 설정은 [llm.py](ewha/ewha_pipeline/ewha_rag/llm.py)에 있다.

## 4. 평가 결과와 한계

| 평가 조건 | 전체 | EWHA | MMLU | 위키 검색 | 형식 오류 |
|---|---:|---:|---:|---:|---:|
| 기존 지문 우선 | 44/50 (88%) | 24/25 | 20/25 | 1 | 1 |
| **지문 우선 + 재독 + 확장 위키 (기본값)** | **44/50 (88%)** | **24/25** | **20/25** | **1** | **0** |
| 본문 근거 인용을 요구한 엄격한 검색 기준 + 재독 | 43/50 (86%) | 24/25 | 19/25 | 22 | 0 |

88% 기본 조건에서 위키를 사용한 문항은 42번 한 개였다. 따라서 이 결과에서 위키 코퍼스 확장의 효과를 별도로 판단하기는 어렵다. 강화한 검색 기준으로 전환했을 때 36·38번은 새로 맞혔고 34·45·46번은 새로 틀렸다.

기존 MMLU 단독 실험과 겹치는 13문항에서 이 브랜치는 8문항을 맞혔다. 오답 5개 중 32번은 클레망소의 역사 사료 해석 문항인데 EWHA로 잘못 분류됐고, 나머지 4개는 MMLU 경로에서 `PASSAGE`로 판정되어 위키를 검색하지 않았다. 분류기는 최종 라벨 한 단어만 내보내므로 오분류의 판단 이유는 로그에서 확인할 수 없다. 별도 재검토 실험에서는 32번을 MMLU로 분류했지만 답은 여전히 틀렸다.

## 5. 실행

개인 `UPSTAGE_API_KEY`를 환경변수나 로컬 `.env`에 설정하고 팀 테스트 파일을 `data/testset.csv`에 둔다. 키, 테스트 파일과 실행 결과는 Git에서 제외하므로 팀에 배포된 파일을 사용한다.

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
python run.py --input data/testset.csv
```

`--output`을 생략하면 `results/responses.csv`와 같은 이름의 요약(`.summary.csv`), 문항별 선택지 및 정답(`.review.csv`), 오답표(`.errors.csv`)를 생성한다. 입력에 `answers`가 없으면 미채점으로 표시한다. 과제용 응답 CSV에는 `question_id,responses` 두 열만 있다. 검색과 모델 호출 상세는 `.details.jsonl`과 `.calls.jsonl`에 기록한다.

| 비교 옵션 | 동작 |
|---|---|
| `--no-answer-reread` | 답변 생성에서 재독 지시를 끈다. |
| `--wiki-index-dir mmlu/wiki_index/full_build` | 확장 전 팀 인덱스를 사용한다. |
| `--wiki-method bm25` / `faiss` / `hybrid` | 위키 검색 방식을 지정한다. |
| `--wiki-query-mode full` | 위키 검색어에 보기 텍스트를 포함한다. |

코드와 데이터의 위치는 [이화 학칙 파이프라인](ewha/), [MMLU 검색기와 위키 인덱스](mmlu/), [통합 파이프라인](pipeline/)에서 확인할 수 있다.
