# Fall-2026-NLP-RAG

이화여대 학칙과 MMLU-Pro 객관식 문제를 푸는 RAG 시스템이다. 분류 전에 학칙 발췌문 3개를 검색해 Solar에 질문과 함께 보낸다. 학칙에 의존하는 문항은 학칙을 검색하고, 일반 문항은 지문만으로 풀거나 위키백과를 검색한다. 통합 검색과 답변 생성에는 Solar Mini 4를 사용한다.

## 실행

Python 3.10 이상에서 실행한다. Upstage 키는 환경 변수 `UPSTAGE_API_KEY` 또는 로컬 `.env`에 설정한다.

```sh
python -m pip install -r ewha/ewha_pipeline/requirements.txt
python run.py --input data/test_samples.csv --output results/responses.csv
```

입력 파일은 수업에서 제공한 CSV다. `prompts` 열이 필요하고 `question_id`가 있으면 그대로 쓴다. Grounded Router는 기본으로 켜져 있고 `--no-route-grounded`로 끈다.

출력은 `question_id,responses` 두 열이다. 답변 재요청 후에도 유효한 선택지가 없으면 첫 보기를 내보내고 `.details.jsonl`에 `answer_fallback`을 남긴다.

## 검색 자료

- 학칙은 수업에서 제공한 PDF를 사용한다. 전처리 방법은 [학칙 문서](ewha/README.md)에 있다.
- 일반 문항은 MediaWiki Action API로 수집한 영어 위키백과 69개 문서를 사용한다. [위키 원본 ZIP](https://drive.google.com/file/d/1JiDWu5nz8xUmMNnmDphSVVre56GreDXj/view?usp=drivesdk)의 `base/sources.json`과 `additional/manifest.json`에 출처, 판본 및 수집일이 있다. 동일한 ZIP을 제출 파일에도 포함했다.
- 평가 문항과 정답은 검색 자료에서 제외했다. 이전 학기 평가 자료는 개발 중 설정 비교에 사용했다.

## 올해 연습문항 결과

수업에서 받은 25문항을 버전별로 세 번씩 실행했다. 아래 수치는 답변 형식 보완 전 실행에서 얻었다.

| 라우터 | 1회 | 2회 | 3회 | 평균 |
|---|---:|---:|---:|---:|
| Grounded | 21/25 | 21/25 | 19/25 | 81.3% |
| 기본 | 21/25 | 21/25 | 21/25 | 84.0% |

두 버전 모두 이 25문항에서 도메인 분류 오류가 없었다.
