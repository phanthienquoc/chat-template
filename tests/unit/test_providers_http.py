import httpx
import pytest

from rag_contracts.ports.errors import ProviderRateLimited
from rag_clients.providers.anthropic import AnthropicLlmProvider
from rag_clients.providers.bedrock import BedrockLlmProvider
from rag_clients.providers.cohere import CohereRerankProvider
from rag_clients.providers.openai import OpenAIEmbeddingProvider, OpenAILlmProvider
from rag_clients.providers.pinecone_inference import (
    PineconeInferenceEmbeddingProvider,
    PineconeInferenceRerankProvider,
)


@pytest.mark.asyncio
async def test_openai_llm_maps_response_and_usage():
    def handler(request):
        assert request.headers["Authorization"] == "Bearer test-key"
        body = __import__("json").loads(request.content)
        assert body["messages"][0]["role"] == "system"
        return httpx.Response(
            200,
            json={
                "model": "gpt-test",
                "choices": [{"message": {"content": "answer"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 7},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAILlmProvider(api_key="test-key", model="gpt-test", client=client)
        result = await provider.generate("question", system_prompt="system")
    assert result.text == "answer"
    assert result.input_tokens == 12
    assert result.output_tokens == 7


@pytest.mark.asyncio
async def test_openai_embedding_checks_dimension():
    def handler(request):
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [0.1, 0.2]}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAIEmbeddingProvider(
            api_key="test-key", model="embed-test", dimension=3, client=client
        )
        with pytest.raises(ValueError, match="dimension"):
            await provider.embed(["hello"])


@pytest.mark.asyncio
async def test_anthropic_provider_maps_text_and_usage():
    def handler(request):
        assert request.headers["anthropic-version"] == "2023-06-01"
        return httpx.Response(
            200,
            json={
                "model": "claude-test",
                "content": [{"type": "text", "text": "hello"}],
                "usage": {"input_tokens": 4, "output_tokens": 5},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AnthropicLlmProvider(api_key="secret", model="claude-test", client=client)
        result = await provider.generate("prompt")
    assert result.text == "hello"
    assert result.input_tokens == 4


@pytest.mark.asyncio
async def test_cohere_rerank_maps_indices_and_scores():
    def handler(request):
        return httpx.Response(
            200,
            json={"results": [{"index": 1, "relevance_score": 0.95}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = CohereRerankProvider(api_key="secret", model="rerank-test", client=client)
        result = await provider.rerank("query", ["a", "b"], top_n=1)
    assert result[0].index == 1
    assert result[0].score == 0.95


@pytest.mark.asyncio
async def test_pinecone_embedding_uses_query_or_passage_mode():
    def handler(request):
        import json

        body = json.loads(request.content)
        assert body["parameters"]["input_type"] == "passage"
        return httpx.Response(
            200,
            json={
                "data": [{
                    "values": [0.1, 0.2],
                    "sparse_values": {"indices": [2, 8], "values": [0.4, 0.7]},
                }]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = PineconeInferenceEmbeddingProvider(
            api_key="secret", model="embed-test", dimension=2, client=client
        )
        result = await provider.embed(["passage"], input_type="passage")
    assert result[0].values == (0.1, 0.2)
    assert result[0].sparse_indices == (2, 8)
    assert result[0].sparse_values == (0.4, 0.7)


@pytest.mark.asyncio
async def test_provider_429_is_normalized():
    async def handler(request):
        return httpx.Response(429, json={"error": "rate limited"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAILlmProvider(api_key="secret", model="gpt-test", client=client)
        with pytest.raises(ProviderRateLimited):
            await provider.generate("prompt")


@pytest.mark.asyncio
async def test_pinecone_rerank_maps_ordered_indices_and_scores():
    def handler(request):
        assert request.url.path == "/rerank"
        assert request.headers["X-Pinecone-API-Version"] == "2025-01"
        return httpx.Response(
            200,
            json={"data": [{"index": 1, "score": 0.98}, {"index": 0, "score": 0.72}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = PineconeInferenceRerankProvider(
            api_key="secret", model="rerank-test", client=client
        )
        result = await provider.rerank("revenue", ["first", "second"], top_n=2)

    assert [(item.index, item.score) for item in result] == [(1, 0.98), (0, 0.72)]


@pytest.mark.asyncio
async def test_pinecone_rerank_rejects_out_of_range_and_duplicate_indices():
    async def out_of_range(request):
        return httpx.Response(200, json={"data": [{"index": 2, "score": 0.9}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(out_of_range)) as client:
        provider = PineconeInferenceRerankProvider(
            api_key="secret", model="rerank-test", client=client
        )
        with pytest.raises(ValueError, match="outside"):
            await provider.rerank("q", ["only-one"], top_n=1)

    async def duplicate(request):
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "score": 0.9}, {"index": 0, "score": 0.8}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(duplicate)) as client:
        provider = PineconeInferenceRerankProvider(
            api_key="secret", model="rerank-test", client=client
        )
        with pytest.raises(ValueError, match="duplicate"):
            await provider.rerank("q", ["only-one"], top_n=1)


@pytest.mark.asyncio
async def test_pinecone_rerank_maps_rate_limit_and_skips_empty_batches():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={"error": "rate limited"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = PineconeInferenceRerankProvider(
            api_key="secret", model="rerank-test", client=client
        )
        assert await provider.rerank("q", [], top_n=1) == []
        assert calls == []
        with pytest.raises(ProviderRateLimited):
            await provider.rerank("q", ["doc"], top_n=1)


@pytest.mark.asyncio
async def test_openai_stream_yields_incremental_text_and_usage():
    import json

    def handler(request):
        body = json.loads(request.content)
        assert body["stream"] is True
        assert body["stream_options"]["include_usage"] is True
        events = [
            {"model": "gpt-test", "choices": [{"delta": {"content": "first "}}]},
            {"model": "gpt-test", "choices": [{"delta": {"content": "second"}}]},
            {"model": "gpt-test", "choices": [], "usage": {"prompt_tokens": 8, "completion_tokens": 3}},
        ]
        return httpx.Response(
            200,
            text="".join(f"data: {json.dumps(event)}\n\n" for event in events) + "data: [DONE]\n\n",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAILlmProvider(api_key="secret", model="gpt-test", client=client)
        events = [event async for event in provider.stream("question")]

    assert [event.text for event in events[:-1]] == ["first ", "second"]
    assert events[-1].input_tokens == 8
    assert events[-1].output_tokens == 3


@pytest.mark.asyncio
async def test_anthropic_stream_yields_text_and_usage():
    import json

    def handler(request):
        body = json.loads(request.content)
        assert body["stream"] is True
        events = [
            {"type": "message_start", "message": {"model": "claude-test", "usage": {"input_tokens": 6}}},
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "hello"}},
            {"type": "message_delta", "usage": {"output_tokens": 2}},
            {"type": "message_stop"},
        ]
        return httpx.Response(
            200,
            text="".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AnthropicLlmProvider(api_key="secret", model="claude-test", client=client)
        events = [event async for event in provider.stream("question")]

    assert events[0].text == "hello"
    assert events[-1].input_tokens == 6
    assert events[-1].output_tokens == 2


@pytest.mark.asyncio
async def test_bedrock_stream_maps_deltas_and_final_usage():
    class FakeBedrock:
        def converse_stream(self, **kwargs):
            assert kwargs["modelId"] == "bedrock-test"
            return {
                "stream": iter([
                    {"contentBlockDelta": {"delta": {"text": "one "}}},
                    {"contentBlockDelta": {"delta": {"text": "two"}}},
                    {"metadata": {"usage": {"inputTokens": 9, "outputTokens": 4}}},
                    {"messageStop": {"stopReason": "end_turn"}},
                ])
            }

    provider = BedrockLlmProvider(client=FakeBedrock(), model="bedrock-test")
    events = [event async for event in provider.stream("question")]

    assert [event.text for event in events[:-1]] == ["one ", "two"]
    assert events[-1].input_tokens == 9
    assert events[-1].output_tokens == 4


@pytest.mark.asyncio
async def test_openai_stream_closes_upstream_on_consumer_cancellation():
    import asyncio

    class BlockingSseBody(httpx.AsyncByteStream):
        def __init__(self):
            self.closed = False
            self.first = True

        async def __aiter__(self):
            yield b'data: {"model":"gpt-test","choices":[{"delta":{"content":"first"}}]}\\n\\n'
            await asyncio.Event().wait()

        async def aclose(self):
            self.closed = True

    body = BlockingSseBody()

    def handler(request):
        return httpx.Response(200, stream=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAILlmProvider(api_key="secret", model="gpt-test", client=client)
        stream = provider.stream("question")
        first = await anext(stream)
        assert first.text == "first"
        await stream.aclose()

    assert body.closed is True

@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("event", "error_type"),
    [
        ({"throttlingException": {"message": "private provider detail"}}, "ProviderRateLimited"),
        ({"serviceUnavailableException": {"message": "private provider detail"}}, "ProviderUnavailable"),
        ({"internalServerException": {"message": "private provider detail"}}, "ProviderUnavailable"),
        ({"guardrailIntervened": {"trace": {}}}, "ContentBlocked"),
        ({"modelStreamErrorException": {"originalStatusCode": 503}}, "ProviderUnavailable"),
    ],
)
async def test_bedrock_stream_normalizes_stream_error_events(event, error_type):
    from rag_contracts.ports import errors

    class FakeBedrock:
        def converse_stream(self, **kwargs):
            return {"stream": iter([event])}

    provider = BedrockLlmProvider(client=FakeBedrock(), model="bedrock-test")
    expected = getattr(errors, error_type)
    with pytest.raises(expected):
        _ = [item async for item in provider.stream("question")]


@pytest.mark.asyncio
async def test_bedrock_stream_cancellation_closes_once_and_joins_blocked_read():
    import asyncio
    import threading

    entered_read = threading.Event()
    release_read = threading.Event()

    class BlockingStream:
        def __init__(self):
            self.close_calls = 0
            self.next_calls = 0
            self.active_reads = 0
            self.overlapping_reads = False

        def __iter__(self):
            return self

        def __next__(self):
            self.next_calls += 1
            self.active_reads += 1
            if self.active_reads > 1:
                self.overlapping_reads = True
            entered_read.set()
            try:
                if not release_read.wait(timeout=2):
                    raise RuntimeError("test stream close did not release blocked read")
                raise StopIteration
            finally:
                self.active_reads -= 1

        def close(self):
            self.close_calls += 1
            release_read.set()

    class FakeBedrock:
        def __init__(self, stream):
            self.stream = stream

        def converse_stream(self, **kwargs):
            return {"stream": self.stream}

    stream = BlockingStream()
    provider = BedrockLlmProvider(
        client=FakeBedrock(stream), model="bedrock-test"
    )

    async def consume():
        async for _event in provider.stream("question"):
            pass

    consumer = asyncio.create_task(consume())
    await asyncio.to_thread(entered_read.wait, 1)
    assert entered_read.is_set()

    consumer.cancel()
    with pytest.raises(asyncio.CancelledError):
        await consumer

    assert stream.close_calls == 1
    assert stream.next_calls == 1
    assert stream.active_reads == 0
    assert stream.overlapping_reads is False
