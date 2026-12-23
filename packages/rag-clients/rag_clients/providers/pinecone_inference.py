"""Pinecone Inference API embedding and reranking adapters."""

from __future__ import annotations

import math
from typing import Literal, Sequence

import httpx

from rag_contracts.ports.interfaces import Embedding, RankedDocument
from rag_clients.providers.http_utils import map_transport_error, raise_provider_error


class PineconeInferenceEmbeddingProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int,
        client: httpx.AsyncClient | None = None,
        api_version: str = "2025-01",
    ) -> None:
        if not api_key or not model:
            raise ValueError("Pinecone API key and embedding model are required")
        if dimension < 1:
            raise ValueError("embedding dimension must be positive")
        self.api_key = api_key
        self.model = model
        self.dimension = dimension
        self.api_version = api_version
        self.client = client or httpx.AsyncClient(timeout=45.0)

    async def embed(
        self,
        texts: Sequence[str],
        *,
        input_type: Literal["query", "passage"] = "query",
    ) -> list[Embedding]:
        if not texts:
            return []
        try:
            response = await self.client.post(
                "https://api.pinecone.io/embed",
                headers={
                    "Api-Key": self.api_key,
                    "X-Pinecone-API-Version": self.api_version,
                },
                json={
                    "model": self.model,
                    "inputs": [{"text": text} for text in texts],
                    "parameters": {"input_type": input_type, "truncate": "END"},
                },
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
        payload = response.json()
        data = payload.get("data", [])
        embeddings = []
        for item in data:
            sparse = item.get("sparse_values", item.get("sparseValues", {}))
            if isinstance(sparse, dict):
                sparse_indices = tuple(int(value) for value in sparse.get("indices", []))
                sparse_values = tuple(float(value) for value in sparse.get("values", []))
            else:
                sparse_indices = ()
                sparse_values = ()
            values = tuple(float(value) for value in item.get("values", []))
            if any(not math.isfinite(value) for value in values):
                raise ValueError("Pinecone embedding contains a non-finite value")
            if len(sparse_indices) != len(sparse_values):
                raise ValueError("Pinecone sparse embedding indices and values do not match")
            embeddings.append(
                Embedding(
                    values=values,
                    sparse_indices=sparse_indices,
                    sparse_values=sparse_values,
                )
            )
        if len(embeddings) != len(texts):
            raise ValueError("Pinecone returned an unexpected number of embeddings")
        if any(len(item.values) != self.dimension for item in embeddings):
            raise ValueError("Pinecone embedding dimension does not match configured index")
        return embeddings


class PineconeInferenceRerankProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
        api_version: str = "2025-01",
    ) -> None:
        if not api_key or not model:
            raise ValueError("Pinecone API key and rerank model are required")
        self.api_key = api_key
        self.model = model
        self.api_version = api_version
        self.client = client or httpx.AsyncClient(timeout=45.0)

    async def rerank(
        self, query: str, documents: Sequence[str], *, top_n: int
    ) -> list[RankedDocument]:
        if not 1 <= top_n <= 100:
            raise ValueError("top_n must be between 1 and 100")
        if not documents:
            return []
        try:
            response = await self.client.post(
                "https://api.pinecone.io/rerank",
                headers={
                    "Api-Key": self.api_key,
                    "X-Pinecone-API-Version": self.api_version,
                },
                json={
                    "model": self.model,
                    "query": query,
                    "documents": list(documents),
                    "top_n": min(top_n, len(documents)),
                },
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
        payload = response.json()
        raw_results = payload.get("data", payload.get("results", []))
        if not isinstance(raw_results, list):
            raise ValueError("Pinecone rerank response data must be a list")
        results: list[RankedDocument] = []
        seen_indices: set[int] = set()
        for item in raw_results:
            if not isinstance(item, dict):
                raise ValueError("Pinecone rerank result must be an object")
            try:
                index = int(item["index"])
                score = float(item.get("score", item.get("relevance_score")))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Pinecone rerank result has an invalid index or score") from exc
            if not 0 <= index < len(documents):
                raise ValueError("Pinecone rerank result index is outside the document batch")
            if index in seen_indices:
                raise ValueError("Pinecone rerank response contains a duplicate document index")
            if not math.isfinite(score):
                raise ValueError("Pinecone rerank score must be finite")
            seen_indices.add(index)
            results.append(RankedDocument(index=index, score=score))
        if len(results) > min(top_n, len(documents)):
            raise ValueError("Pinecone rerank response exceeded the requested top_n")
        return results
