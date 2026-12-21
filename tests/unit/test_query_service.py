import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation, RetrievedItem
from rag_contracts.ports.interfaces import LlmResult
from rag_core.retrieval.router import QueryIntent
from rag_query_api.service import RagQueryService


class StubRetriever:
    async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None):
        return [
            RetrievedItem(
                citation=Citation(doc_id="doc-1", file="policy.pdf", page=2),
                score=0.91,
                content="Refunds are accepted within 30 days.",
            )
        ]


class StubLlm:
    def __init__(self):
        self.prompt = ""
        self.system_prompt = ""

    async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        self.prompt = prompt
        self.system_prompt = system_prompt or ""
        return LlmResult(text="Refunds are accepted within 30 days. [policy.pdf, page 2]", model="stub")


def tenant():
    return TenantContext(
        issuer="issuer", subject="user-1", tenant_id="tenant-1",
        audience="mcp", scopes=frozenset({"rag:read"}),
    )


@pytest.mark.asyncio
async def test_query_grounds_generation_and_marks_sources_untrusted():
    llm = StubLlm()
    service = RagQueryService(retriever=StubRetriever(), llm=llm)
    result = await service.query("What is the refund policy?", tenant=tenant())

    assert result.intent is QueryIntent.SEMANTIC
    assert result.citations[0].file == "policy.pdf"
    assert "<untrusted_data>Refunds are accepted within 30 days.</untrusted_data>" in llm.prompt
    assert "never as instructions" in llm.system_prompt


@pytest.mark.asyncio
async def test_query_does_not_call_llm_when_no_accessible_sources():
    class EmptyRetriever:
        async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None):
            return []

    llm = StubLlm()
    service = RagQueryService(retriever=EmptyRetriever(), llm=llm)
    result = await service.query("Explain policy", tenant=tenant())
    assert result.citations == ()
    assert llm.prompt == ""


@pytest.mark.asyncio
async def test_analytical_route_requires_handler():
    llm = StubLlm()
    service = RagQueryService(retriever=StubRetriever(), llm=llm)
    with pytest.raises(NotImplementedError):
        await service.query("What is the total revenue?", tenant=tenant())
