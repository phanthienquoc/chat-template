"""Anthropic Messages API adapter."""

from __future__ import annotations

import json
from typing import AsyncIterator

import httpx

from rag_contracts.ports.errors import ProviderError, ProviderRateLimited, ProviderUnavailable
from rag_contracts.ports.interfaces import LlmResult, LlmStreamDelta, LlmStreamFinal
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

    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LlmStreamDelta | LlmStreamFinal]:
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        if system_prompt:
            payload["system"] = system_prompt
        final_model = self.model
        input_tokens = output_tokens = 0
        completed = False
        try:
            async with self.client.stream(
                "POST",
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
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
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError as exc:
                        raise ProviderError("Anthropic returned an invalid stream event") from exc
                    event_type = event.get("type")
                    if event_type == "error":
                        error_type = (event.get("error") or {}).get("type", "provider_error")
                        if error_type in {"overloaded_error", "api_error"}:
                            raise ProviderUnavailable("Anthropic stream is temporarily unavailable")
                        if error_type == "rate_limit_error":
                            raise ProviderRateLimited("Anthropic rate limit exceeded")
                        raise ProviderError("Anthropic stream failed")
                    if event_type == "message_start":
                        message = event.get("message") or {}
                        final_model = message.get("model", final_model)
                        usage = message.get("usage") or {}
                        input_tokens = int(usage.get("input_tokens", input_tokens))
                    elif event_type == "content_block_delta":
                        delta = event.get("delta") or {}
                        text = delta.get("text")
                        if isinstance(text, str) and text:
                            yield LlmStreamDelta(text=text)
                    elif event_type == "message_delta":
                        usage = event.get("usage") or {}
                        output_tokens = int(usage.get("output_tokens", output_tokens))
                    elif event_type == "message_stop":
                        completed = True
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        if not completed:
            raise ProviderUnavailable("Anthropic stream ended before message_stop")
        yield LlmStreamFinal(
            model=final_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

