from fastapi.testclient import TestClient

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation, RetrievedItem
from rag_contracts.ports.interfaces import LlmResult, LlmStreamDelta, LlmStreamFinal
from rag_query_api.app import create_app
from rag_query_api.service import RagQueryService


class StubRetriever:
    async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
        return [
            RetrievedItem(
                citation=Citation(doc_id="doc-1", file="guide.pdf", page=1),
                score=0.8,
                content="The guide says hello.",
            )
        ]


class StubLlm:
    async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        return LlmResult(text="Hello from the guide.", model="stub")

    async def stream(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        yield LlmStreamDelta(text="Hello ")
        yield LlmStreamDelta(text="from the guide.")
        yield LlmStreamFinal(model="stub", input_tokens=2, output_tokens=4)


def tenant(scopes=frozenset({"rag:read"})):
    return TenantContext(
        issuer="issuer", subject="user-1", tenant_id="tenant-1",
        audience="mcp", scopes=scopes,
    )


def test_query_endpoint_streams_required_sse_events():
    service = RagQueryService(retriever=StubRetriever(), llm=StubLlm())
    client = TestClient(create_app(service, lambda: tenant()))
    response = client.post("/v1/query", json={"query": "Say hello"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: status" in response.text
    assert "event: citations" in response.text
    assert "event: delta" in response.text
    assert "event: done" in response.text


def test_query_endpoint_requires_read_scope():
    service = RagQueryService(retriever=StubRetriever(), llm=StubLlm())
    client = TestClient(create_app(service, lambda: tenant(frozenset({"rag:write"}))))
    response = client.post("/v1/query", json={"query": "Say hello"})
    assert response.status_code == 403


def test_query_endpoint_streams_multiple_provider_deltas_in_order():
    service = RagQueryService(retriever=StubRetriever(), llm=StubLlm())
    client = TestClient(create_app(service, lambda: tenant()))
    response = client.post("/v1/query", json={"query": "Say hello"})

    events = response.text.split("\\n\\n")
    deltas = [event for event in events if event.startswith("event: delta")]
    assert len(deltas) == 2
    assert '"text":"Hello "' in deltas[0]
    assert '"text":"from the guide."' in deltas[1]
    assert response.text.index("event: delta") < response.text.index("event: done")


def test_query_endpoint_emits_error_without_false_done_when_provider_fails():
    class FailingLlm(StubLlm):
        async def stream(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
            yield LlmStreamDelta(text="partial")
            from rag_contracts.ports.errors import ProviderUnavailable
            raise ProviderUnavailable("upstream unavailable")

    service = RagQueryService(retriever=StubRetriever(), llm=FailingLlm())
    client = TestClient(create_app(service, lambda: tenant()))
    response = client.post("/v1/query", json={"query": "Say hello"})

    assert "event: delta" in response.text
    assert "event: error" in response.text
    assert "provider_unavailable" in response.text
    assert "event: done" not in response.text


def test_query_endpoint_preserves_quota_error_in_sse_stream():
    from fastapi import HTTPException

    class QuotaRejectedService(RagQueryService):
        async def stream_query(self, question, *, tenant, top_k=5, filters=None):
            raise HTTPException(
                status_code=429,
                detail="Tenant quota exceeded: requests",
                headers={"Retry-After": "60"},
            )
            yield ("done", {})

    service = QuotaRejectedService(retriever=StubRetriever(), llm=StubLlm())
    client = TestClient(create_app(service, lambda: tenant()))
    response = client.post("/v1/query", json={"query": "Say hello"})

    assert response.status_code == 200
    assert "event: error" in response.text
    assert '"code":"quota_exceeded"' in response.text
    assert '"retry_after":60' in response.text
    assert "event: done" not in response.text
