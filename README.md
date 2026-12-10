# Fall-2026-NLP-RAG · 위키 검색 방식 평가 결과

[브랜치별 BM25·FAISS·하이브리드 정답률과 오답 CSV](reports/wiki-methods/README.md)

아래는 이 결과 브랜치의 기반 코드인 지문 우선 + 조건부 쿼리 확장 파이프라인의 설명이다.

이화여대 학칙과 일반 학문(MMLU) 객관식 문항을 함께 처리하는 실험 브랜치다.
**같은 50문항에서 45문항(90%)**을 맞혔다. MMLU에서 본문 근거가 충분한 경우 바로
답하고, 나머지 MMLU 문항에서만 확장 위키를 두 가지 검색어로 조회한다.

## 1. EWHA·MMLU 분류

Solar에 문항 본문과 전체 보기를 전달하고, **정답을 결정하는 근거**로 경로를 고르게 한다.
이화의 학칙·학사제도·조직·공식 정보가 필요하면 `EWHA`, 일반 학문이나 사례 추론이면
`MMLU`다. 학교명이 생략돼도 대학 고유 규정이 필요하면 EWHA이며, 학교가 사례 배경일
뿐이면 MMLU다. 언어와 문항 번호는 기준에서 제외한다. 퓨샷 예시는 각 경로에 두 개씩
넣었다. 출력이 두 라벨에 해당하지 않으면 `--source`로 지정한 출처로 보내며 기본값은
`ewha`다. 90% 실험에선 `--route-recheck`를 끈 상태로 평가했다.

- **EWHA**는 팀 학칙 인덱스에서 BM25와 FAISS 결과를 RRF로 합친다. 문제에서 요구한
  학년도의 입학정원 표가 있으면 우선 배치하고, 최종 학칙 구절 4개를 전달한다.
- **MMLU**는 다음 단계에서 문항 안의 정보만으로 보기를 구분할 수 있는지 판단한다.

## 2. MMLU의 엄격한 지문 판단

1. 본문에 제공된 사료·인용문·표·명시된 규칙의 단서가 있거나, 수치와 계산 규칙이
   함께 있는 문항만 검색 생략 후보로 본다. 사건 묘사만 있는 법학 사례는 검색으로 보낸다.
2. 후보 문항에 대해 Solar가 `{"decision":"PASSAGE","quote":"…"}`를 출력하면 인용이
   보기를 제외한 **본문에 실제로 있는 문구**인지 확인한다. 다섯 단어 이상이고 질문 문장으로
   끝나지 않는 인용을 받았을 때 `PASSAGE`로 확정한다. 이 경로에서는 본문과 보기만 사용한다.
3. 본문에 외부 정의·개념·법리가 빠져 있거나, 검색 생략 후보가 아니거나, 모델 출력과 인용을
   확인하지 못하면 `SEARCH`로 처리한다. 인용 확인은 본문에 해당 문구가 있음을 확인하는
   절차이며, 근거의 충분성은 여전히 모델 판단에 의존한다.

## 3. 위키 검색과 쿼리 확장

1. 원래 문항 본문을 검색어로 사용해 **확장 위키에서 상위 4구절**을 조회한다.
2. Solar에 문항과 보기를 전달해, 답을 고르기 전에 보기를 구분하는 **개념·동의어·전문 용어 2~3개**를
   영어 검색 구문으로 제안하게 한다. 유효한 구문으로 같은 인덱스에서 상위 4구절을 다시 조회한다.
3. 두 순위에 **Reciprocal Rank Fusion(RRF)**을 적용한다. 구절 ID가 겹치면 같은 후보로 합쳐
   두 검색에서 받은 순위 점수를 더한다. 최종 4구절을 선택하고, 확장 출력이 유효하지 않으면
   첫 검색 결과를 사용한다. 각 위키 검색은 기본으로 BM25와 FAISS를 결합한 하이브리드 검색이다.

[확장 인덱스](mmlu/wiki_index/expanded_build)는 기존 1,590구절에 기초 위키 문서 30편에서
얻은 277구절을 추가한 것이다. 신규 원본 API 응답, 요청 URL, 수집일과 문서 판본은
[수집 매니페스트](mmlu/wiki_index/coverage_sources/manifest.json)에서 확인할 수 있다.
Wikipedia 기사 텍스트는 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)에 따른다.

## 4. 답변 생성과 프롬프트

최종 생성에는 원래 문항과 **전체 보기**, 검색 경로일 경우 선택된 근거 구절을 전달한다.
기본 재독 지시는 답을 고르기 전에 원문과 보기를 읽고 부정 표현·예외·범위·시점을 점검하도록
한다. 최종 답안은 `[ANSWER]: (X)` 형식이다. 분류·확장·답변 생성에
`solar-mini4-260922`를 사용하고, 생성 한도는 문항당 최대 5회·요청당 최대 4,096토큰이다.

[EWHA·MMLU 분류](pipeline/rag.py#L104) · [지문 충분성 판단](pipeline/rag.py#L184) · [쿼리 확장](pipeline/rag.py#L244)

<details>
<summary>실제 분류·쿼리 확장 프롬프트</summary>

**EWHA·MMLU 분류**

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

**지문 충분성 판단**

```text
Be conservative about skipping Wikipedia. Inspect the original
question and ALL options. Use only information explicitly present in the question stem,
including any passage, table, dates, quantities, or rules supplied by the question.

Return SEARCH whenever comparing the options needs any fact, definition, legal doctrine,
scientific concept, theory, or historical background not stated in the stem. A long legal
or clinical hypothetical is still SEARCH when its applicable rule is absent. A quoted
historical source is SEARCH if the question asks for external background. Facts or
definitions appearing only in the options do not count as supplied evidence.

Return PASSAGE only when one option can be distinguished from the others using the stem
alone. Copy a decisive sentence or clause verbatim from the stem to support the decision.
A question that supplies the quantities and the rule needed for arithmetic can be PASSAGE.
If there is any doubt, return SEARCH.

Output only one JSON object in one of these formats:
{"decision":"SEARCH"}
{"decision":"PASSAGE","quote":"a decisive sentence or clause copied from the stem"}
Do not select an option or explain the answer.
```

**쿼리 확장**

```text
Propose two or three short English search phrases for
retrieving evidence from Wikipedia. Given the question and all choices, identify the
concept, doctrine, or distinction that would separate plausible choices. Add synonyms
or technical names that may not be in the original question. Prefer general topic terms
over details unique to the scenario. Do not answer or select a choice. Return only a
JSON array of two or three short phrases, such as ["search phrase", "related concept"].
```

</details>

## 5. 같은 50문항 평가

| 설정 | 전체 | EWHA | MMLU | 위키 검색 | 쿼리 확장 |
|---|---:|---:|---:|---:|---:|
| 지문 우선 | 44/50 (88%) | 24/25 | 20/25 | 1 | 0 |
| 완화된 지문 기준 + 조건부 확장 | 44/50 (88%) | 24/25 | 20/25 | 1 | 1 |
| 엄격한 지문 기준 + 원래 검색어 | 43/50 (86%) | 24/25 | 19/25 | 22 | 0 |
| MMLU 검색 경로 전체에 쿼리 확장 | 45/50 (90%) | 24/25 | 21/25 | 24 | 24 |
| **엄격한 지문 기준 + 조건부 쿼리 확장 (기본값)** | **45/50 (90%)** | **24/25** | **21/25** | **22** | **22** |

기본값은 41·44번을 본문 근거로 맞혔다. MMLU인 32번은 최초 단계에서 EWHA로 잘못
분류됐다. 전 문항의 선택지는 MMLU 검색 경로 전체에 쿼리 확장을 적용한 실험과 같았고,
위키 검색과 쿼리 확장을 각각 두 문항 줄였다. 답안 형식 오류는 0건이었다.

## 실행

`UPSTAGE_API_KEY`를 환경변수 또는 로컬 `.env`에 설정하고, 팀에서 받은 평가 파일을
`data/testset.csv`에 둔다. 키, 평가 입력과 실행 결과는 Git에서 제외한다.

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
python run.py --input data/testset.csv --output results/responses.csv
```

기본값은 엄격한 지문 판단, 쿼리 확장, 답변 전 재독을 모두 켠 조건이다.
`--no-query-expansion`으로 원래 검색어만 쓰고, `--no-passage-first`로 모든 MMLU 경로에서
검색·확장을 실행할 수 있다. `--no-answer-reread`는 답변 전 재독을 끈다.

과제용 `responses.csv`의 열은 `question_id,responses`다. 함께 저장되는 `.summary.csv`,
`.review.csv`, `.errors.csv`에서 요약, 문항별 선택지, 오답을 확인할 수 있다.
`.details.jsonl`에는 분류 결과와 인용 확인 상태, 원래·확장 검색 후보, 최종 근거가 기록된다.
