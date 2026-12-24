"""AWS Bedrock Converse, Titan Embeddings and Cohere Rerank adapters."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any, AsyncIterator, Sequence

from botocore.exceptions import BotoCoreError, ClientError

from rag_contracts.ports.errors import (
    ContentBlocked,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
)
from rag_contracts.ports.interfaces import (
    Embedding, LlmResult, LlmStreamDelta, LlmStreamFinal, RankedDocument,
)

logger = logging.getLogger(__name__)


def _map_bedrock_error(error: Exception) -> Exception:
    if isinstance(error, ClientError):
        code = error.response.get("Error", {}).get("Code", "")
        status_code = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        if status_code == 429 or code in {"ThrottlingException", "TooManyRequestsException"}:
            return ProviderRateLimited("Bedrock rate limit exceeded")
        if status_code >= 500 or code in {"ServiceUnavailableException", "ModelTimeoutException"}:
            return ProviderUnavailable("Bedrock model is temporarily unavailable")
        if code in {"ContentFilteredException", "GuardrailIntervenedException"}:
            return ContentBlocked("Bedrock guardrail blocked the request")
        return ProviderError(f"Bedrock request failed: {code}")
    if isinstance(error, BotoCoreError):
        return ProviderUnavailable("Bedrock transport failed")
    return ProviderError("Bedrock request failed")


def _raise_bedrock_stream_error(event: dict[str, Any]) -> None:
    """Normalize Bedrock ConverseStream exception events without exposing payloads."""
    if "throttlingException" in event or "serviceQuotaExceededException" in event:
        raise ProviderRateLimited("Bedrock stream rate limit exceeded")
    if any(
        key in event
        for key in (
            "serviceUnavailableException",
            "internalServerException",
            "modelTimeoutException",
        )
    ):
        raise ProviderUnavailable("Bedrock stream is temporarily unavailable")
    if "guardrailIntervened" in event or "contentFilteredException" in event:
        raise ContentBlocked("Bedrock stream was blocked by a guardrail")
    if "modelStreamErrorException" in event:
        detail = event.get("modelStreamErrorException") or {}
        status = detail.get("originalStatusCode")
        if status == 429:
            raise ProviderRateLimited("Bedrock stream rate limit exceeded")
        if isinstance(status, int) and status >= 500:
            raise ProviderUnavailable("Bedrock stream is temporarily unavailable")
        raise ProviderError("Bedrock model stream failed")
    if "validationException" in event or "accessDeniedException" in event:
        raise ProviderError("Bedrock stream request was rejected")


class BedrockLlmProvider:
    def __init__(self, *, client: Any, model: str) -> None:
        if not model:
            raise ValueError("Bedrock model id is required")
        self.client = client
        self.model = model

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> LlmResult:
        arguments: dict[str, Any] = {
            "modelId": self.model,
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": {"temperature": temperature, "maxTokens": max_tokens},
        }
        if system_prompt:
            arguments["system"] = [{"text": system_prompt}]
        try:
            response = await asyncio.to_thread(self.client.converse, **arguments)
        except (ClientError, BotoCoreError) as exc:
            raise _map_bedrock_error(exc) from exc
        output = response.get("output", {}).get("message", {}).get("content", [])
        text = "".join(item.get("text", "") for item in output if "text" in item)
        usage = response.get("usage", {})
        return LlmResult(
            text=text,
            model=self.model,
            input_tokens=int(usage.get("inputTokens", 0)),
            output_tokens=int(usage.get("outputTokens", 0)),
        )


    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LlmStreamDelta | LlmStreamFinal]:
        arguments: dict[str, Any] = {
            "modelId": self.model,
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": {"temperature": temperature, "maxTokens": max_tokens},
        }
        if system_prompt:
            arguments["system"] = [{"text": system_prompt}]
        try:
            response = await asyncio.to_thread(self.client.converse_stream, **arguments)
            stream = response["stream"]
            # A single executor thread owns all iterator reads. Only one read is
            # outstanding at a time, which also bounds the async handoff to one event.
            from concurrent.futures import ThreadPoolExecutor

            iterator = iter(stream)
            sentinel = object()
            loop = asyncio.get_running_loop()
            executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bedrock-stream")
            close_started = False

            async def close_once() -> None:
                nonlocal close_started
                if close_started:
                    return
                close_started = True
                close = getattr(stream, "close", None)
                if callable(close):
                    await asyncio.to_thread(close)

            input_tokens = output_tokens = 0
            completed = False
            try:
                while True:
                    read = loop.run_in_executor(executor, next, iterator, sentinel)
                    try:
                        event = await asyncio.shield(read)
                    except asyncio.CancelledError:
                        # close() is the transport interrupt for the one in-flight read.
                        # Do not submit another next() or issue a second close.
                        try:
                            await asyncio.shield(asyncio.create_task(close_once()))
                        except Exception:
                            pass  # Preserve the original cancellation.
                        try:
                            await asyncio.shield(read)
                        except BaseException:
                            pass
                        raise
                    if event is sentinel:
                        break
                    _raise_bedrock_stream_error(event)
                    if "messageStop" in event:
                        completed = True
                    delta = (
                        event.get("contentBlockDelta", {})
                        .get("delta", {})
                        .get("text")
                    )
                    if isinstance(delta, str) and delta:
                        yield LlmStreamDelta(text=delta)
                    metadata = event.get("metadata", {}).get("usage", {})
                    if metadata:
                        input_tokens = int(metadata.get("inputTokens", input_tokens))
                        output_tokens = int(metadata.get("outputTokens", output_tokens))
            finally:
                active_exception = sys.exc_info()[0] is not None
                try:
                    try:
                        await close_once()
                    except Exception as close_error:
                        logger.warning(
                            "Bedrock stream cleanup failed (%s)",
                            type(close_error).__name__,
                        )
                        if not active_exception:
                            raise ProviderUnavailable(
                                "Bedrock stream cleanup failed"
                            ) from None
                finally:
                    # wait=True prevents an unbounded detached iterator thread.
                    await asyncio.to_thread(executor.shutdown, wait=True)
        except (ClientError, BotoCoreError) as exc:
            raise _map_bedrock_error(exc) from exc
        if not completed:
            raise ProviderUnavailable("Bedrock stream ended before messageStop")
        yield LlmStreamFinal(
            model=self.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


class BedrockEmbeddingProvider:
    def __init__(self, *, client: Any, model: str, dimension: int) -> None:
        if not model or dimension < 1:
            raise ValueError("model and positive embedding dimension are required")
        self.client = client
        self.model = model
        self.dimension = dimension

    async def embed(
        self, texts: Sequence[str], *, input_type: str = "query"
    ) -> list[Embedding]:
        results: list[Embedding] = []
        for text in texts:
            body = json.dumps(
                {"inputText": text, "dimensions": self.dimension, "normalize": True}
            )
            try:
                response = await asyncio.to_thread(
                    self.client.invoke_model,
                    modelId=self.model,
                    body=body,
                    accept="application/json",
                    contentType="application/json",
                )
            except (ClientError, BotoCoreError) as exc:
                raise _map_bedrock_error(exc) from exc
            payload = json.loads(response["body"].read())
            values = tuple(payload.get("embedding", []))
            if len(values) != self.dimension:
                raise ValueError("Bedrock embedding dimension does not match configured index")
            results.append(Embedding(values=values))
        return results


class BedrockRerankProvider:
    def __init__(self, *, client: Any, model: str) -> None:
        if not model:
            raise ValueError("Bedrock rerank model id is required")
        self.client = client
        self.model = model

    async def rerank(
        self, query: str, documents: Sequence[str], *, top_n: int
    ) -> list[RankedDocument]:
        if not 1 <= top_n <= 100:
            raise ValueError("top_n must be between 1 and 100")
        if not documents:
            return []
        body = json.dumps(
            {"query": query, "documents": list(documents), "top_n": min(top_n, len(documents))}
        )
        try:
            response = await asyncio.to_thread(
                self.client.invoke_model,
                modelId=self.model,
                body=body,
                accept="application/json",
                contentType="application/json",
            )
        except (ClientError, BotoCoreError) as exc:
            raise _map_bedrock_error(exc) from exc
        payload = json.loads(response["body"].read())
        return [
            RankedDocument(index=int(item["index"]), score=float(item["relevance_score"]))
            for item in payload.get("results", [])
        ]
