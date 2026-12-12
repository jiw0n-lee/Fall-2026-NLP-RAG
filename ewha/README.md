# 이화여대 학칙 검색

수업에서 제공한 학칙 PDF를 조항 단위로 나눈다. 긴 조항은 줄 경계에 맞춰 약 600자 단위로 자르고, 인접 구절에 최대 100자를 겹친다. 표의 제목과 행, 부칙, 개정 기록을 보존한다.

- `preprocessing/`에서 PDF를 전처리한다.
- `ewha_pipeline/retriever/`에 학칙 발췌문과 검색 인덱스가 있다.
- 통합 실행은 저장소 최상위의 `run.py`를 사용한다.

PDF 전처리부터 다시 실행하려면 수업 PDF를 이 폴더에 `ewha.pdf`로 둔다.

```sh
cd ewha
python -m pip install pymupdf
mkdir -p data
python -m preprocessing.build_passages
```

검색기는 발췌문과 인덱스의 해시 일치를 확인한다. 발췌문을 변경하면 인덱스도 다시 만들어야 한다.
