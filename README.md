# Fall-2026-NLP-RAG

이화여대 학칙과 MMLU-Pro 객관식 문제를 푸는 RAG 시스템이다. 분류 전에 학칙 발췌문 4개를 검색해 Solar에 질문과 함께 보낸다. 학칙에 의존하는 문항은 학칙을 검색하고, 일반 문항은 지문만으로 풀거나 위키백과를 검색한다. 통합 검색과 답변 생성에는 Solar Mini 4를 사용한다.

## 실행

Python 3.10 이상에서 실행한다. Upstage 키는 환경 변수 `UPSTAGE_API_KEY` 또는 로컬 `.env`에 설정한다.

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
python run.py --input data/test_samples.csv --output results/responses.csv
```

올해 수업에서 제공한 CSV를 `data/test_samples.csv`에 둔다. `prompts` 열이 필요하고 `question_id`가 있으면 그대로 쓴다. 문항마다 Grounded Router로 풀이 경로를 정한다.

출력은 `question_id,responses` 두 열이다. 답변 재요청 후에도 유효한 선택지가 없으면 첫 보기를 내보내고 `.details.jsonl`에 `answer_fallback`을 남긴다.

## 검색 자료

- 학칙은 수업에서 제공한 PDF를 사용한다. 전처리 방법은 [학칙 문서](ewha/README.md)에 있다.
- 일반 문항은 MediaWiki Action API로 수집한 영어 위키백과 문서를 사용한다. 보강 전 자료는 69편이다. [위키 원본 ZIP](https://drive.google.com/file/d/1JiDWu5nz8xUmMNnmDphSVVre56GreDXj/view?usp=drivesdk)의 `base/sources.json`과 `additional/manifest.json`에 출처, 판본 및 수집일이 있다. 이 ZIP에는 보강 전 69편이 들어 있다. 추가 16편의 API 응답과 수집 정보는 [보강 원본 자료](mmlu/wiki_index/supplemental_sources/)에 있다.
- 평가 문항과 정답은 검색 자료에서 제외했다. 이전 학기 평가 자료는 개발 중 설정 비교에 사용했다.

## grounded-router에서 가져온 구조

이 브랜치는 원본 `grounded-router`의 커밋 `3156ffd`에서 시작했다.
지원님이 적용한 Grounded Router는 문항과 전체 보기, 학칙 검색 상위 3개 조항을 받아 해당 조항으로 답을 결정할 수 있는지 판단한다.
EWHA는 학칙 하이브리드 검색으로 풀고, MMLU는 지문에 근거가 충분하면 바로 푼다. 외부 근거가 필요하면 원래 검색어와 확장 검색어로 위키를 검색하고 RRF로 합쳐 최대 4구절을 사용한다. 답변 전 재독도 원본에 포함되어 있다.

## jisu/new-work 변경 사항

- MMLU 기본 위키 인덱스를 `expanded_build`에서 [`supplemental_build`](mmlu/wiki_index/supplemental_build/)로 바꿨다. 영어 위키백과 문서 16편과 155구절을 추가해 총 85편, 2,022구절이다. 추가 문서와 판본은 [출처 목록](mmlu/wiki_index/supplemental_sources/manifest.json)에서 확인할 수 있다.
- MMLU 답변 프롬프트에 근거 사용 지침을 추가했다. 정의, 예외, 시점 등 보기를 가르는 조건을 설명하는 구절만 사용한다. 그런 구절이 없으면 지문의 직접 근거, 문제에 제시된 계산 조건, 관련 배경지식을 문제 유형에 맞게 사용한다. 기존 답변 호출 안에서 적용한다.
- 실험용 실행 옵션을 정리하고, 보강 인덱스와 근거 사용 지침을 기본 설정에 포함했다.

## 같은 50문항으로 5회 비교

EWHA와 MMLU 각 25문항으로 원본과 현재 기본값을 각각 5회 평가했다. 각 회차에서 두 버전이 같은 요청을 보낸 단계는 응답을 공유했다. 이 표는 올해 수업 연습문항 25개와 별도의 개발용 50문항 결과다.

| 지표 | 원본 grounded-router | jisu/new-work | 변화 |
| --- | ---: | ---: | ---: |
| 전체 | 84.0% (210/250) | 89.2% (223/250) | +5.2%p |
| MMLU | 76.8% (96/125) | 87.2% (109/125) | +10.4%p |
| EWHA | 91.2% (114/125) | 91.2% (114/125) | 0%p |

| 회차 | 원본 전체 (/50) | 보강 전체 (/50) | 원본 MMLU (/25) | 보강 MMLU (/25) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 42 | 44 | 20 | 22 |
| 2 | 43 | 46 | 20 | 23 |
| 3 | 41 | 43 | 18 | 20 |
| 4 | 41 | 44 | 18 | 21 |
| 5 | 43 | 46 | 20 | 23 |

39번은 0/5에서 5/5로 개선됐다. 38번과 48번은 두 버전 모두 0/5였다.
이 비교는 보강 인덱스와 프롬프트를 함께 적용한 결과다. 개발에 사용한 50문항으로 평가했다.

[회차별 정답 수 CSV](reports/grounded-router-comparison/accuracy-by-round.csv)
