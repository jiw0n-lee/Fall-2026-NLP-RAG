# jisu/new-work × D11 프롬프트 실험

기준은 jiw0n-lee/Fall-2026-NLP-RAG의 jisu/new-work 커밋 `8ed5379ba535b60862bb4e1dd7f19c1e0b0704ca`입니다.
기존 설명과 과거 수치는 README_jisu.md와 reports에 있습니다. 이번 실험 결과는 실행 후 results에서 확인하세요.

## 데이터 준비

실제 실험에는 기존 50문항 파일이 필요합니다. 루트에 data 폴더를 만들고 원본 testset.csv 또는 통합 test_samples.csv를 넣으세요. 25문항 샘플은 비교 대상이 아닙니다. compare.py는 두 파일 중 검증된 파일을 자동 선택합니다. run.py에서 testset.csv를 쓸 때는 --input data/testset.csv를 추가하세요. check_offline.py는 예시 문항을 생성하므로 파일 없이 실행할 수 있습니다.

## Windows PowerShell

ZIP을 새 폴더에 풀고 VS Code에서 run.py가 보이는 프로젝트 폴더를 엽니다. Python 3.12 권장.
가상환경 활성화 없이 아래 순서로 설치하고 확인합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ewha/ewha_pipeline/requirements.txt
.\.venv\Scripts\python.exe check_offline.py
```

PASS는 모의 API로 두 조건의 실행을 검증했다는 의미입니다. 실제 정확도는 측정하지 않습니다.
실제 실행 시 run.py 옆에 .env 파일을 UTF-8로 저장하고 한 줄에 UPSTAGE_API_KEY=발급받은키 형태로 적습니다.
같은 이름의 환경변수가 우선합니다. 키를 공유하거나 Git에 올리지 마세요.

### 원하는 명령 하나를 선택하세요

D11만 한 번 실행합니다. 50문항이며 같은 출력 이름으로 재실행하면 이전 결과를 덮어씁니다.

```powershell
.\.venv\Scripts\python.exe run.py --experiment E01 --output results/E01.csv
```

기준과 D11을 각각 한 번 비교합니다. 기본 100문항 처리이며 API 비용이 발생합니다.

```powershell
.\.venv\Scripts\python.exe compare.py --runs 1
```

노트북처럼 각각 5회 비교하려면 --runs 5로 변경합니다. 총 500문항이며 1회 실행보다 비용과 시간이 늘어납니다.
조건별 독립 실행이므로 검색 결과와 라우팅도 달라질 수 있습니다. 동일한 검색 결과를 고정한 생성 전용 실험으로 해석하지 마세요.
추가로 편향 방지와 분야별 지침의 효과를 분리하려면 --modes E00 D09 D10 E01을 붙입니다.

## 실험 설정

| 옵션 | MMLU 답변 생성에 적용되는 지침 |
|---|---|
| E00 | jisu/new-work 원본. run.py 기본값 |
| D09 | 원본 + D07 검색 편향 방지 |
| D10 | 원본 + 공식 분야 지침 |
| E01 또는 D11 | 원본 + 공식 분야 지침 + D07 |

첨부 Prompt_수정_실험.ipynb의 최종 통합 실험을 이 브랜치에 이식했습니다. 별도 M19 실행기나 이전 탐색 실험의 산출물에 의존하지 않습니다.
원본 노트북의 M19 결과와 직접 비교하려면 기준이 달라진 점을 고려하세요.
pipeline/d11_config.json은 노트북의 OFFICIAL_DOMAIN_KEYWORDS, OFFICIAL_DOMAIN_PROMPTS, ADVANCED_PROMPTS["D07"]에서 추출했습니다.
pipeline/d11.py는 질문 본문 2배, 보기 1배로 키워드 점수를 합칩니다. 구문은 2점, 단어는 1점이고 영역별 중복 키워드는 한 번만 셉니다.
법학, 심리학, 경영학, 철학, 역사학 중 최고점 동률 또는 0점이면 General로 처리합니다. 이때 E01에서는 D07만 추가합니다.
pipeline/rag.py에서 MMLU로 라우팅된 최종 답변 단계에만 적용하며 지문 전용 문항과 재요청도 포함합니다.
이화 지침, 기존 근거 사용 지침, supplemental_build 인덱스, 검색과 분류 로직은 유지했습니다. 분야 판별에 추가 API 호출은 없습니다.
문항당 최대 5회 제한은 채팅 호출에 적용하며 임베딩은 별도입니다.

## 결과 확인

- compare.py는 실행마다 results/compare_시각 폴더를 생성합니다. 한 조건이 완료될 때마다 표를 갱신합니다.
- summary.csv는 조건별 평균과 표본 표준편차를 표시합니다. 한 번만 실행한 경우 표준편차는 비어 있습니다.
- rounds.csv는 회차별 정답 수와 정확도(%), 채팅 호출 수와 오류, 대체 답안 수, 소요 시간(초)을 기록합니다.
- questions.csv에서 run과 question_id를 기준으로 각 조건의 선택, 정답, 정오, 라우팅, 분야와 프롬프트 변경 여부를 비교합니다.
- 조건별 run_01 등 하위 폴더에 responses.csv, review, errors, summary, calls, details 파일이 저장됩니다. details.jsonl에는 문항별 분야 점수도 있습니다.
- 정확도는 최종 출력 기준이며 답변 추출 실패 시 원본 코드가 선택한 첫 보기까지 포함합니다. chat_errors, fallbacks와 변경 건수(changed)를 함께 확인하세요.
- compare.py는 원본 data/testset.csv 또는 통합 data/test_samples.csv의 해시를 확인합니다. 노트북과 같은 순서로 앞 25개는 EWHA, 뒤 25개는 MMLU로 평가합니다. 정답과 그룹은 모델 입력에서 제외합니다.
- 다른 CSV는 run.py --input 파일경로 --experiment E01 --output results/custom.csv로 실행하세요. prompts 필수, question_id 및 answers 선택입니다.
- 수업용 문항과 정답은 저장소에서 제외했습니다. 공개 저장소에 ZIP이나 결과 로그를 올리지 마세요.
