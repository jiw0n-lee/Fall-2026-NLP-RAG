# 이화여대 학칙 파트

## 최종 파이프라인 요약

1. **검색 전 (Query)**: 문제 앞의 `QUESTIONn)`만 지우고, 보기 (A)~(D)까지 포함한 문제 전체를 검색어로 씁니다.
2. **검색 후 (Retrieval)**: BM25 상위 10개와 solar-embedding(FAISS) 상위 10개를 RRF(k=60)로 합칩니다. 질문에 "2010학년도"처럼 연도가 있으면 그 연도의 입학정원 표를 맨 앞에 두고 다른 연도의 입학정원 표는 뺍니다. 그다음 상위 5개를 발췌문으로 씁니다.
3. **생성 (Answer)**: Solar Mini를 한 번만 호출합니다(T=0, reasoning_effort none, max_tokens 4096). 검증이나 수정 단계는 없고, 프롬프트는 한국어 4단계 프롬프트입니다. 답은 `[ANSWER]: (X)` 태그에서 읽습니다.

자세한 내용과 결과는 [`ewha_pipeline/README.md`](ewha_pipeline/README.md)에 있습니다.

## PDF 전처리

PDF 파싱, 조항 분할, 구절 내보내기 코드는 [`preprocessing/`](preprocessing/)에 있습니다.

학칙 PDF에서 본문을 추출하고, 입학정원표와 학위표의 행·열 관계를 복원합니다. 본문은 조항 단위로 묶고, 긴 구절은 600자를 기준으로 줄 경계에서 나눕니다. 앞뒤 조각은 최대 약 100자까지 줄 단위로 겹치며, 긴 표를 나눈 조각에는 표 제목을 반복합니다. 부칙과 개정·신설·삭제 표시는 유지합니다.

수업에서 제공한 `ewha.pdf`를 이 `ewha/` 폴더에 둔 다음 실행합니다. 전처리에는 PyMuPDF가 필요합니다.

```bash
cd ewha
python -m pip install pymupdf
mkdir -p data
python -m preprocessing.build_passages
```

`data/ewha.txt`, `data/ewha.jsonl`, `data/ewha.csv`에 같은 301개 구절을 저장합니다. 각 구절에는 ID, 조항명, 분할 순서, 원본 페이지, 장 제목을 포함한 본문이 들어갑니다.

## 학칙 문제 풀이

RAG 파이프라인은 [`ewha_pipeline/`](ewha_pipeline/)에 있습니다. 위 전처리에서 만든 301개 구절(`ewha_pipeline/retriever/ewha.txt`)을 검색에 씁니다.

```bash
cd ewha/ewha_pipeline
pip install -r requirements.txt
export UPSTAGE_API_KEY=...
python run.py data/lastyear_ewha25.csv outputs/lastyear25.csv
python eval.py outputs/lastyear25.csv data/lastyear_ewha25.csv
```
