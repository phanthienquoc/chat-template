from fastapi.testclient import TestClient

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation, RetrievedItem
from rag_contracts.ports.interfaces import LlmResult
from rag_query_api.app import create_app
from rag_query_api.service import RagQueryService


class StubRetriever:
    async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None):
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
