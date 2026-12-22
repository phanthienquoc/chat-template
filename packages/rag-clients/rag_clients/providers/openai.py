"""OpenAI chat-completions and embeddings adapters."""

from __future__ import annotations

import json
from typing import AsyncIterator, Literal, Sequence

import httpx

from rag_contracts.ports.errors import ProviderError
from rag_contracts.ports.interfaces import Embedding, LlmResult, LlmStreamDelta, LlmStreamFinal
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


    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LlmStreamDelta | LlmStreamFinal]:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        final_model = self.model
        input_tokens = output_tokens = 0
        completed = False
        try:
            async with self.client.stream(
                "POST",
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            ) as response:
                if not response.is_success:
                    await response.aread()
                    raise_provider_error(response)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data:
                        continue
                    if data == "[DONE]":
                        completed = True
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError as exc:
                        raise ProviderError("OpenAI returned an invalid stream event") from exc
                    if chunk.get("error"):
                        raise ProviderError("OpenAI stream failed")
                    final_model = chunk.get("model", final_model)
                    usage = chunk.get("usage") or {}
                    input_tokens = int(usage.get("prompt_tokens", input_tokens))
                    output_tokens = int(usage.get("completion_tokens", output_tokens))
                    choices = chunk.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        text = delta.get("content")
                        if isinstance(text, str) and text:
                            yield LlmStreamDelta(text=text)
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        if not completed:
            raise ProviderError("OpenAI stream ended before its completion marker")
        yield LlmStreamFinal(
            model=final_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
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
