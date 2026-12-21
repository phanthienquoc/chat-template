"""Anthropic Messages API adapter."""

from __future__ import annotations

import httpx

from rag_contracts.ports.interfaces import LlmResult
from rag_clients.providers.http_utils import map_transport_error, raise_provider_error


class AnthropicLlmProvider:
    def __init__(
        self, *, api_key: str, model: str, client: httpx.AsyncClient | None = None
    ) -> None:
        if not api_key or not model:
            raise ValueError("Anthropic API key and model are required")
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
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            payload["system"] = system_prompt
        try:
            response = await self.client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
        result = response.json()
        text = "".join(
            block.get("text", "") for block in result.get("content", [])
            if block.get("type") == "text"
        )
        usage = result.get("usage", {})
        return LlmResult(
            text=text,
            model=result.get("model", self.model),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
        )
