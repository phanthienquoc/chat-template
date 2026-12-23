"""Cohere Rerank API adapter."""

from __future__ import annotations

from typing import Sequence

import httpx

from rag_contracts.ports.interfaces import RankedDocument
from rag_clients.providers.http_utils import map_transport_error, raise_provider_error


class CohereRerankProvider:
    def __init__(
        self, *, api_key: str, model: str, client: httpx.AsyncClient | None = None
    ) -> None:
        if not api_key or not model:
            raise ValueError("Cohere API key and model are required")
        self.api_key = api_key
        self.model = model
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
                "https://api.cohere.com/v2/rerank",
                headers={"Authorization": f"Bearer {self.api_key}"},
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
        return [
            RankedDocument(index=int(item["index"]), score=float(item["relevance_score"]))
            for item in payload.get("results", [])
        ]
