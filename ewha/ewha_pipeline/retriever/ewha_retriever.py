
import hashlib
import json
import re

from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np

from ewha_bm25 import BM25Index, load_chunks


PASSAGE_MODEL = "solar-embedding-2-passage"
QUERY_MODEL = "solar-embedding-2-query"

CANDIDATE_K = 10
TOP_K = 3
RRF_K = 60


class EwhaRetriever:

    def __init__(
        self,
        client,
        data_path="ewha.txt",
        index_dir="ewha_index"
    ):

        self.client = client

        data_path = Path(data_path)
        index_dir = Path(index_dir)

        self.chunks = load_chunks(str(data_path))

        self.chunk_lookup = {
            chunk["chunk_id"]: chunk
            for chunk in self.chunks
        }

        self.bm25 = BM25Index(self.chunks)

        self.index = faiss.read_index(
            str(index_dir / "ewha_faiss.index")
        )

        with open(
            index_dir / "ewha_metadata.json",
            "r",
            encoding="utf-8"
        ) as file:

            self.metadata = json.load(file)

        self.chunk_ids = self.metadata["chunk_ids"]

        raw_text = data_path.read_text(
            encoding="utf-8"
        )

        dataset_hash = hashlib.sha256(
            raw_text.encode("utf-8")
        ).hexdigest()

        if dataset_hash != self.metadata["dataset_hash"]:
            raise ValueError("Dataset hash mismatch.")

        if self.index.ntotal != len(self.chunk_ids):
            raise ValueError("Index size mismatch.")

        if self.index.d != self.metadata["embedding_dimension"]:
            raise ValueError("Embedding dimension mismatch.")

        if self.metadata["embedding_model"] != PASSAGE_MODEL:
            raise ValueError("Passage model mismatch.")

        if self.metadata["query_model"] != QUERY_MODEL:
            raise ValueError("Query model mismatch.")

        if self.chunk_ids != [
            chunk["chunk_id"] for chunk in self.chunks
        ]:
            raise ValueError("Chunk order mismatch.")

        if len(self.chunk_ids) != len(self.chunk_lookup):
            raise ValueError("Duplicate chunk IDs.")


    def search_faiss(self, query, top_k=CANDIDATE_K):

        response = self.client.embeddings.create(
            model=QUERY_MODEL,
            input=[query],
            encoding_format="float"
        )

        query_embedding = np.array(
            [response.data[0].embedding],
            dtype=np.float32
        )

        if query_embedding.shape[1] != self.index.d:
            raise ValueError("Query dimension mismatch.")

        if not np.isfinite(query_embedding).all():
            raise ValueError("Invalid query embedding.")

        if np.linalg.norm(query_embedding) == 0:
            raise ValueError("Zero query vector.")

        faiss.normalize_L2(query_embedding)

        scores, indices = self.index.search(
            query_embedding,
            min(top_k, self.index.ntotal)
        )

        return [
            self.chunk_ids[idx]
            for idx in indices[0]
            if idx >= 0
        ]


    def search_bm25(self, query, top_k=CANDIDATE_K):

        results = self.bm25.search_bm25(
            query,
            top_k=top_k
        )

        ranked_ids = [
            result["chunk_id"]
            for result in results
        ]

        return list(dict.fromkeys(ranked_ids))[:top_k]


    @staticmethod
    def reciprocal_rank_fusion(rankings, k=RRF_K):

        rrf_scores = defaultdict(float)

        for ranked_ids in rankings:

            unique_ids = list(dict.fromkeys(ranked_ids))

            for rank, chunk_id in enumerate(
                unique_ids,
                start=1
            ):

                rrf_scores[chunk_id] += (
                    1.0 / (k + rank)
                )

        ranked_results = sorted(
            rrf_scores.items(),
            key=lambda item: (-item[1], item[0])
        )

        return [
            chunk_id
            for chunk_id, score in ranked_results
        ]


    def retrieve_ewha(
        self,
        query,
        top_k=TOP_K,
        method="hybrid",
        return_details=False
    ):

        if not isinstance(query, str):
            raise TypeError("Query must be a string.")

        query = re.sub(
            r"^\s*QUESTION\s*\d+\s*\)\s*",
            "",
            query,
            flags=re.IGNORECASE
        ).strip()

        if not query:
            raise ValueError("Query must not be empty.")

        if not 0 < top_k <= CANDIDATE_K:
            raise ValueError("Invalid top-k value.")

        method = method.lower()

        if method not in ["bm25", "faiss", "hybrid"]:
            raise ValueError("Unsupported retrieval method.")

        bm25_ids = []
        faiss_ids = []

        if method in ["bm25", "hybrid"]:

            bm25_ids = self.search_bm25(query)

        if method in ["faiss", "hybrid"]:

            faiss_ids = self.search_faiss(query)

        if method == "bm25":

            ranked_ids = bm25_ids

        elif method == "faiss":

            ranked_ids = faiss_ids

        else:

            ranked_ids = self.reciprocal_rank_fusion(
                [bm25_ids, faiss_ids]
            )

        selected_ids = ranked_ids[:top_k]

        if len(selected_ids) != top_k:
            raise ValueError("Insufficient retrieved chunks.")

        selected_chunks = [
            self.chunk_lookup[chunk_id]
            for chunk_id in selected_ids
        ]

        context_parts = []

        for rank, chunk in enumerate(
            selected_chunks,
            start=1
        ):

            pages = chunk.get(
                "pdf_pages",
                chunk.get("page", "")
            )

            if isinstance(pages, (list, tuple)):

                pages = ", ".join(
                    str(page) for page in pages
                )

            context_parts.append(
                f"[{rank}]\n"
                f"Page: {pages}\n"
                f"{chunk['text']}"
            )

        context = "\n\n".join(context_parts)

        if return_details:

            return {
                "method": method,
                "chunk_ids": selected_ids,
                "chunks": selected_chunks,
                "context": context,
                "bm25_ranked_ids": bm25_ids,
                "faiss_ranked_ids": faiss_ids,
                "ranked_ids": ranked_ids
            }

        return context


_retriever = None


def initialize_ewha(
    client,
    data_path="ewha.txt",
    index_dir="ewha_index"
):

    global _retriever

    _retriever = EwhaRetriever(
        client=client,
        data_path=data_path,
        index_dir=index_dir
    )

    return _retriever


def retrieve_ewha(
    query,
    top_k=TOP_K,
    method="hybrid",
    return_details=False
):

    if _retriever is None:

        raise RuntimeError(
            "Call initialize_ewha() before retrieval."
        )

    return _retriever.retrieve_ewha(
        query=query,
        top_k=top_k,
        method=method,
        return_details=return_details
    )
