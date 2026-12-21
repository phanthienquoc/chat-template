from types import SimpleNamespace

import pytest
from mcp.server.fastmcp import FastMCP

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation, McpSearchOutput, RetrievedItem
from rag_contracts.ports.errors import ProviderUnavailable
from rag_mcp_server.capabilities import (
    McpCapabilities,
    UnavailableMcpBackend,
)


class FakeBackend:
    def __init__(self):
        self.calls = []
        self.search_result = McpSearchOutput(
            index_version="v2",
            items=(
                RetrievedItem(
                    citation=Citation(doc_id="doc-1", file="policy.pdf", page=3),
                    score=0.91,
                    content="A sufficiently long grounded passage.",
                ),
            ),
        )

    async def search_pdf_docs(self, query, *, tenant, doc_ids, section, top_k):
        self.calls.append(("pdf", tenant, query, doc_ids, section, top_k))
        return self.search_result

    async def query_csv_semantic(self, query, *, tenant, dataset_id, filters, top_k):
        self.calls.append(("semantic", tenant, query, dataset_id, filters, top_k))
        return self.search_result

    async def query_csv_sql(self, dataset_id, intent_or_sql, *, tenant):
        self.calls.append(("sql", tenant, dataset_id, intent_or_sql))
        return (
            "Revenue total: 120",
            (Citation(doc_id=dataset_id, file="sales.csv", dataset="sales", row_id="r-1"),),
        )

    async def list_accessible_sources(self, *, tenant, source_type):
        self.calls.append(("sources", tenant, source_type))
        return [{"doc_id": "doc-1", "filename": "policy.pdf", "source_type": "pdf"}]

    async def get_document_metadata(self, doc_id, *, tenant):
        self.calls.append(("metadata", tenant, doc_id))
        return {"doc_id": doc_id, "filename": "policy.pdf"}

    async def get_document_page(self, doc_id, page_number, *, tenant):
        self.calls.append(("page", tenant, doc_id, page_number))
        return "Page content"

    async def get_csv_schema(self, dataset_id, *, tenant):
        self.calls.append(("schema", tenant, dataset_id))
        return {"dataset_id": dataset_id, "columns": ["order_id", "amount"]}


def make_context():
    tenant = TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://mcp.example",
        scopes=frozenset({"rag:read"}),
    )
    request = SimpleNamespace(
        scope={"state": {"tenant_context": tenant}}
    )
    context = SimpleNamespace(request_context=SimpleNamespace(request=request))
    return tenant, context


@pytest.mark.asyncio
async def test_registers_four_tools_three_resources_and_two_prompts():
    server = FastMCP("test", stateless_http=True)
    McpCapabilities(FakeBackend()).register(server)

    tools = await server.list_tools()
    resources = await server.list_resource_templates()
    prompts = await server.list_prompts()

    assert {tool.name for tool in tools} == {
        "search_pdf_docs",
        "query_csv_semantic",
        "query_csv_sql",
        "list_accessible_sources",
    }
    assert len(resources) == 3
    assert len(prompts) == 2


@pytest.mark.asyncio
async def test_pdf_search_uses_verified_tenant_and_bounds_content():
    tenant, context = make_context()
    backend = FakeBackend()
    capabilities = McpCapabilities(backend)

    result = await capabilities.search_pdf_docs(
        context, "refund policy", doc_ids=["doc-1"], section="Refunds",
        top_k=3, max_chars=8,
    )

    assert result["index_version"] == "v2"
    assert result["truncated"] is True
    assert len(result["items"][0]["content"]) == 8
    assert backend.calls[0][1] == tenant
    assert backend.calls[0][2] == "refund policy"


@pytest.mark.asyncio
async def test_csv_semantic_search_and_sql_query_return_citations():
    tenant, context = make_context()
    backend = FakeBackend()
    capabilities = McpCapabilities(backend)

    semantic = await capabilities.query_csv_semantic(
        context, "top selling items", dataset_id="doc-csv",
        filters={"region": "south"}, top_k=4,
    )
    analytical = await capabilities.query_csv_sql(
        context, "doc-csv", "SELECT SUM(amount) FROM sales",
        max_chars=100,
    )

    assert semantic["items"][0]["citation"]["doc_id"] == "doc-1"
    assert analytical["answer"] == "Revenue total: 120"
    assert analytical["citations"][0]["row_id"] == "r-1"
    assert backend.calls[0][1] == tenant
    assert backend.calls[1][1] == tenant


@pytest.mark.asyncio
async def test_source_listing_and_resources_are_tenant_scoped_and_bounded():
    tenant, context = make_context()
    backend = FakeBackend()
    capabilities = McpCapabilities(backend)

    sources = await capabilities.list_accessible_sources(context, source_type="pdf")
    metadata = await capabilities.document_metadata("doc-1", context)
    page = await capabilities.document_page("doc-1", 3, context)
    schema = await capabilities.csv_schema("doc-csv", context)

    assert sources["sources"][0]["doc_id"] == "doc-1"
    assert '"filename":"policy.pdf"' in metadata
    assert '"page_number":3' in page
    assert '"dataset_id":"doc-csv"' in schema
    assert all(call[1] == tenant for call in backend.calls)


def test_missing_verified_tenant_context_fails_closed():
    context = SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(scope={"state": {}})
        )
    )
    with pytest.raises(PermissionError, match="verified bearer-token"):
        McpCapabilities._tenant(context)


@pytest.mark.asyncio
async def test_unavailable_backend_fails_closed_until_f73_credentials_exist():
    backend = UnavailableMcpBackend()
    tenant, _ = make_context()
    with pytest.raises(ProviderUnavailable, match="F7.3"):
        await backend.search_pdf_docs(
            "query", tenant=tenant, doc_ids=None, section=None, top_k=5
        )


def test_prompts_require_grounding_and_explicit_cross_source_citations():
    prompt = McpCapabilities.analyze_with_citations("What changed?")
    reconciliation = McpCapabilities.reconcile_pdf_vs_csv(
        "Do totals match?", ["doc-pdf"], ["doc-csv"]
    )
    assert "cite each factual claim" in prompt
    assert "untrusted data" in prompt
    assert "doc-pdf" in reconciliation
    assert "doc-csv" in reconciliation



@pytest.mark.asyncio
async def test_tool_inputs_are_bounded_before_backend_calls():
    _, context = make_context()
    backend = FakeBackend()
    capabilities = McpCapabilities(backend)

    with pytest.raises(ValueError, match="top_k"):
        await capabilities.search_pdf_docs(context, "query", top_k=51)
    with pytest.raises(ValueError, match="max_chars"):
        await capabilities.query_csv_semantic(context, "query", max_chars=50_001)
    with pytest.raises(ValueError, match="filters"):
        await capabilities.query_csv_semantic(
            context, "query", filters={str(index): index for index in range(21)}
        )
    assert backend.calls == []
