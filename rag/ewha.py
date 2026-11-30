"""Build the Ewha regulation search index from the preprocessed PDF."""
import json
import os

from preprocessing.ewha import (
    ADDENDUM as ADDENDUM,
    ART as ART,
    ART_NAME as ART_NAME,
    CHAP as CHAP,
    DELETED as DELETED,
    DELETED_ITEM as DELETED_ITEM,
    FINAL as FINAL,
    FORM as FORM,
    HEADER as HEADER,
    _windows as _windows,
    load_chunks as load_chunks,
)
from preprocessing.pdf_parse import extract_lines as extract_lines


def build(pdf_path, cache_dir="index"):
    """Chunk the PDF and load cached embeddings; re-embed only if the chunk texts changed."""
    import numpy as np
    from .llm import embed
    from .retriever import HybridRetriever

    os.makedirs(cache_dir, exist_ok=True)
    cj, cv = f"{cache_dir}/ewha_chunks.json", f"{cache_dir}/ewha_vecs.npy"
    chunks = load_chunks(pdf_path, **FINAL)
    cached = json.load(open(cj, encoding="utf-8")) if os.path.exists(cj) and os.path.exists(cv) else None
    if cached is not None and [c["text"] for c in cached] == [c["text"] for c in chunks]:
        vecs = np.load(cv)
    else:
        vecs = np.asarray(embed([c["text"] for c in chunks]), dtype="float32")
        json.dump(chunks, open(cj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        np.save(cv, vecs)
    return HybridRetriever(chunks, vecs)
