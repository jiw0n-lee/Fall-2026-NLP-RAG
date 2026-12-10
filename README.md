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
팀 MMLU 코드와 `mmlu/wiki_index/full_build`의 인덱스를 사용한다. `--wiki-method`로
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

## MMLU passage-first

문항에 제공된 인용문이나 명시적인 규칙으로 답이 결정되는 경우 위키를 조회하지 않는다. 외부 법리나 이론이 필요한 사례형은 평소대로 검색한다.

상세 로그의 `mmlu_decision`과 `wiki_searched`로 적용 문항을 확인할 수 있다.

### 답변 전 재독과 확장 위키

문항을 기존 퓨샷 프롬프트로 분류한다. MMLU가 `PASSAGE`로 분류되면 위키를
조회하지 않는다. 그 외 MMLU 문항만 `mmlu/wiki_index/expanded_build`에서 검색한다.
모든 답변은 최종 선택 전에 문항과 보기를 한 번 더 읽고 부정 표현, 예외, 범위를 점검한다.

```sh
python run.py --output results/reread-expanded.csv
python run.py --no-answer-reread --wiki-index-dir mmlu/wiki_index/full_build --output results/original-wiki-no-reread.csv
```

확장 인덱스는 기존 1,590개 구절과 신규 위키 문서 30편의 구절 277개를 포함한다.
추가 문서의 원본 API 응답과 판본 URL·수집 시각은 `mmlu/wiki_index/coverage_sources/`에 있다.
Wikipedia 기사 텍스트는 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)에 따른다.

### 엄격한 MMLU 지문 충분성 기준

자료나 계산 규칙이 명시된 문항만 검색 생략 후보로 삼는다. 문항 본문만으로 보기를 구분할 수 있고, 모델이 결정적 근거를 본문에서 그대로 인용한
경우에만 위키 검색을 건너뛴다. 인용문은 보기에서 나온 내용이 아닌지 코드로 확인한다.
사례가 길어도 적용 법리·외부 개념이 본문에 없으면 확장 위키에서 검색한다. 분류 출력이
유효하지 않거나 인용을 확인하지 못해도 검색한다. 상세 로그에 판단과 인용 확인 결과를 남긴다.
