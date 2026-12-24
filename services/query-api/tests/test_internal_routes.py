from __future__ import annotations

from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from rag_contracts.auth import TenantContext
from rag_contracts.mcp_http import (
    AccessibleSourcesResponse,
    CsvSchemaResponse,
    DocumentMetadataResponse,
    DocumentPageResponse,
)
from rag_contracts.models import Citation, RetrievedItem
from rag_query_api.app import create_app


def tenant(*scopes: str) -> TenantContext:
    return TenantContext(
        issuer="https://mcp.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://query.example",
        scopes=frozenset(scopes),
    )


def build_client(scopes: tuple[str, ...] = ("rag:query", "rag:read")):
    service = AsyncMock()
    service.active_index = "index-v1"
    service.retrieve_items.return_value = [
        RetrievedItem(
            citation=Citation(doc_id="doc-1", file="policy.pdf", page=1),
            score=0.9,
            content="approved content",
        )
    ]
    service.run_analytics.return_value = ("2 rows", (), True)
    docs = AsyncMock()
    docs.list_sources.return_value = AccessibleSourcesResponse(sources=(), truncated=False)
    docs.document_metadata.return_value = DocumentMetadataResponse(
        doc_id="doc-1", filename="policy.pdf", content_type="application/pdf",
        status="INDEXED", page_count=1, version_hash="a" * 64,
    )
    docs.document_page.return_value = DocumentPageResponse(
        doc_id="doc-1", page_number=1, content_markdown="# Page", truncated=False,
    )
    docs.csv_schema.return_value = CsvSchemaResponse(dataset_id="dataset-1", columns=(), truncated=False)
    app = create_app(
        service,
        lambda: tenant("rag:read"),
        internal_tenant_provider=lambda: tenant(*scopes),
        doc_service_client=docs,
    )
    return TestClient(app), service, docs


def test_pdf_search_uses_query_scope_and_bounded_retrieval():
    client, service, _ = build_client()
    response = client.post(
        "/internal/v1/mcp/pdf/search",
        json={"query": "policy", "doc_ids": ["doc-1"], "top_k": 1},
    )
    assert response.status_code == 200
    assert response.json()["items"][0]["citation"]["doc_id"] == "doc-1"
    service.retrieve_items.assert_awaited_once()
    assert service.retrieve_items.await_args.kwargs["metadata_filters"]["source_type"] == {"$eq": "pdf"}


def test_csv_semantic_search_applies_dataset_and_scalar_filters():
    client, service, _ = build_client()
    response = client.post(
        "/internal/v1/mcp/csv/semantic-query",
        json={"query": "revenue", "dataset_id": "dataset-1", "filters": {"region": "south"}},
    )
    assert response.status_code == 200
    filters = service.retrieve_items.await_args.kwargs["metadata_filters"]
    assert filters["source_type"] == {"$eq": "csv"}
    assert filters["dataset_id"] == {"$eq": "dataset-1"}
    assert filters["region"] == {"$eq": "south"}


def test_csv_sql_is_dataset_bound_and_returns_truncation():
    client, service, _ = build_client()
    response = client.post(
        "/internal/v1/mcp/csv/sql-query",
        json={"dataset_id": "dataset-1", "intent_or_sql": "total revenue"},
    )
    assert response.status_code == 200
    assert response.json()["truncated"] is True
    assert service.run_analytics.await_args.kwargs["dataset_id"] == "dataset-1"


def test_read_routes_delegate_only_with_verified_tenant_context():
    client, _, docs = build_client()
    assert client.get("/internal/v1/mcp/sources?source_type=pdf").status_code == 200
    assert client.get("/internal/v1/mcp/documents/doc-1/metadata").json()["filename"] == "policy.pdf"
    assert client.get("/internal/v1/mcp/documents/doc-1/pages/1").json()["page_number"] == 1
    assert client.get("/internal/v1/mcp/csv-datasets/dataset-1/schema").status_code == 200
    assert docs.list_sources.await_args.kwargs["tenant"].tenant_id == "tenant-1"
    assert docs.document_metadata.await_args.kwargs["tenant"].subject == "user-1"


def test_query_scope_denial_uses_common_downstream_error():
    client, _, _ = build_client(("rag:read",))
    response = client.post(
        "/internal/v1/mcp/pdf/search", json={"query": "policy", "top_k": 3}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    assert "detail" not in response.json()


def test_missing_internal_auth_provider_fails_closed():
    client, _, _ = build_client()
    # A separate app with no internal dependency must never expose the routes.
    from rag_query_api.app import create_app
    from unittest.mock import AsyncMock
    app = create_app(AsyncMock(), lambda: tenant("rag:read"))
    response = TestClient(app).post(
        "/internal/v1/mcp/pdf/search", json={"query": "policy", "top_k": 3}
    )
    assert response.status_code == 503
    assert response.json()["code"] == "UNAVAILABLE"


def test_internal_request_body_is_bounded_before_model_parsing():
    client, _, _ = build_client()
    response = client.post(
        "/internal/v1/mcp/pdf/search",
        content=b'{"query":"' + b"x" * (64 * 1024) + b'"}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_ARGUMENT"


def test_search_content_is_clipped_and_marks_response_truncated():
    client, service, _ = build_client()
    service.retrieve_items.return_value = [
        RetrievedItem(
            citation=Citation(doc_id="doc-1", file="policy.pdf", page=1),
            score=0.9,
            content="x" * 5000,
        )
    ]
    response = client.post(
        "/internal/v1/mcp/pdf/search",
        json={"query": "policy", "top_k": 1},
    )
    assert response.status_code == 200
    assert response.json()["truncated"] is True
    assert len(response.json()["items"][0]["content"]) == 4096


def test_read_scope_denial_is_mapped_before_doc_service_lookup():
    client, _, docs = build_client(("rag:query",))
    response = client.get("/internal/v1/mcp/documents/doc-1/metadata")
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
    docs.document_metadata.assert_not_awaited()
