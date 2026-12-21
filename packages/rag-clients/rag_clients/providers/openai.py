"""OpenAI chat-completions and embeddings adapters."""

from __future__ import annotations

from typing import Literal, Sequence

import httpx

from rag_contracts.ports.interfaces import Embedding, LlmResult
from rag_clients.providers.http_utils import map_transport_error, raise_provider_error


class OpenAILlmProvider:
    def __init__(
        self, *, api_key: str, model: str, client: httpx.AsyncClient | None = None
    ) -> None:
        if not api_key or not model:
            raise ValueError("OpenAI API key and model are required")
        self.api_key = api_key
        self.model = model
        self.client = client or httpx.AsyncClient(timeout=45.0)

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> LlmResult:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        try:
            response = await self.client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
        payload = response.json()
        text = payload["choices"][0]["message"]["content"]
        usage = payload.get("usage", {})
        return LlmResult(
            text=text,
            model=payload.get("model", self.model),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
        )


class OpenAIEmbeddingProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key or not model:
            raise ValueError("OpenAI API key and embedding model are required")
        if dimension < 1:
            raise ValueError("embedding dimension must be positive")
        self.api_key = api_key
        self.model = model
        self.dimension = dimension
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
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "input": list(texts), "dimensions": self.dimension},
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
        payload = response.json()
        data = sorted(payload["data"], key=lambda item: item["index"])
        embeddings = [Embedding(values=tuple(item["embedding"])) for item in data]
        if len(embeddings) != len(texts):
            raise ValueError("embedding provider returned an unexpected number of vectors")
        if any(len(item.values) != self.dimension for item in embeddings):
            raise ValueError("embedding dimension does not match configured index dimension")
        return embeddings
