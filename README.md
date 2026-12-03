# Fall-2026-NLP-RAG
[26-2] NLP Team Project

## 이화여대 학칙 PDF 전처리

PDF 파싱, 조항 분할, 구절 내보내기 코드는 [`preprocessing/`](preprocessing/)에 있습니다.

학칙 PDF에서 본문을 추출하고, 입학정원표와 학위표의 행·열 관계를 복원합니다. 본문은 조항 단위로 묶고, 긴 구절은 600자를 기준으로 줄 경계에서 나눕니다. 앞뒤 조각은 최대 약 100자까지 줄 단위로 겹치며, 긴 표를 나눈 조각에는 표 제목을 반복합니다. 부칙과 개정·신설·삭제 표시는 유지합니다.

### 실행 방법

수업에서 제공한 `ewha.pdf`를 저장소 루트에 둔 다음 실행합니다. 전처리에는 PyMuPDF가 필요합니다.

```bash
python -m pip install pymupdf
mkdir -p data
python -m preprocessing.build_passages
```

`data/ewha.txt`, `data/ewha.jsonl`, `data/ewha.csv`에 같은 301개 구절을 저장합니다. 각 구절에는 ID, 조항명, 분할 순서, 원본 페이지, 장 제목을 포함한 본문이 들어갑니다. 이 본문은 BM25와 임베딩 검색에서 공통으로 사용할 수 있습니다.

## 이화여대 학칙 문제 풀이

학칙 문제를 푸는 RAG 파이프라인은 [`ewha_pipeline/`](ewha_pipeline/)에 있습니다. 위 전처리에서 만든 301개 구절(`ewha_pipeline/retriever/ewha.txt`)을 BM25와 임베딩으로 검색해 Solar에게 넘깁니다. 실행 방법과 결과는 [`ewha_pipeline/README.md`](ewha_pipeline/README.md)에 정리했습니다.
