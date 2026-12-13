# 영어 Wikipedia 1-hop 확장

Python 3.10 이상. ZIP을 풀고 expand.py가 있는 폴더를 VS Code에서 연다. 명령의 이메일은 실제 연락처로 교체한다. Windows에서 python이 인식되지 않으면 py를 사용한다.

```sh
python -m pip install -r requirements.txt
python expand.py --check
python -m unittest
python expand.py --contact "your-email@example.com" --per-seed 10
```

## 실험 계획

1. 원본 coverage_sources.zip의 manifest에 있는 30개 seed의 SHA-256과 page ID를 검증한다. 이화 자료와 testset은 읽지 않는다.
2. 영어 Wikipedia w/api.php에서 원본 ID의 prop=links만 요청한다. namespace 0, 500개씩 continue를 끝까지 따라간다. 문서의 탐색 틀 링크도 포함될 수 있다. 원본 본문은 제공된 시점, 링크는 API 조회 시점 기준이다.
3. 원본 제목, 목록·색인·개요 접두어, 명시적인 동음이의 문서, 숫자 제목, 3자 미만 표제어를 걸러낸다. 점수는 원본 본문 내 제목 부분문자열 등장 횟수(최대 10) + 같은 분야에서 추가로 연결한 원본 수 × 3 + 첫 1500자 내 등장 시 2점이다. 괄호 설명은 제거한다. 동점은 제목순이다. 관련도 휴리스틱이므로 일반 용어나 인물이 상위에 올 수 있다.
4. 원본별 한 건씩 순환한다. redirects=1로 제목을 정규화하고 page ID로 전역 중복을 제거한다. 중복·동음이의·빈 본문은 다음 후보로 보충한다. 여러 분야에서 공유하는 문서는 먼저 선택한 원본에 배정한다. 새 문서의 링크는 요청하지 않는다.
5. 기존 30개와 원본당 최대 K개를 결합한다. K=1, 5, 10으로 늘리며 동일한 청킹·검색·생성 설정에서 별도 인덱스를 구축한다. 전체 근거 포함 문항 수, 검색 상위 K개 내 근거 포함 수, 정답 수를 각각 비교한다. 인덱스 구축은 이 스크립트 범위 밖이다.

## 출력 및 재개

- run/links.json은 원본별 직접 링크, run/ranked.json은 점수와 순위다. --per-seed 0이면 여기까지 실행한다.
- run/onehop_k10.zip 안에 coverage_sources/manifest.json, 본문 JSON, 출처 JSON이 있다. manifest의 추가 문서는 hop, seed, score로 구별한다. 검색 인덱싱에는 manifest의 raw_file을 열어 query.pages[0].extract를 사용한다.
- run/summary_k10.json에서 분야별 증가량과 제외 목록을 확인한다. 후보가 부족하면 목표보다 적을 수 있다.
- run/cache는 요청별 성공 응답이다. 중단되면 같은 명령으로 재개한다. 429, 서버 오류 등은 지수 백오프로 최대 6회 시도한다. 동일 폴더에서 동시에 실행하지 않는다. 새로 수집하려면 --out fresh를 붙인다.
- 원본과 결과를 함께 인덱싱하면 중복되므로 결합 ZIP만 사용한다. Wikipedia 원문 재배포 시 각 문서의 출처·기여자 및 라이선스 조건을 확인한다.
배포본에는 원본 30개 및 실제 조회한 링크 캐시와 순위표를 포함했다. DOI, ISBN 등 대표적인 서지 식별자와 일부 인용 서비스도 순위에서 제외한다. 추가 본문은 실행 시 내려받는다.
