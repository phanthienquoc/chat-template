from __future__ import annotations

from fastapi.testclient import TestClient

from rag_contracts.mcp_http import (
    AccessibleSource,
    AccessibleSourcesResponse,
    CsvColumn,
    CsvSchemaResponse,
    DocumentMetadataResponse,
)
from rag_doc_service.app import create_app
from rag_doc_service.service import DocumentPageUnavailable


class FakeDocumentService:
    async def list_accessible_sources(self, tenant_id, principal_id, *, source_type=None):
        assert tenant_id == "tenant-a"
        assert principal_id == "user-a"
        return AccessibleSourcesResponse(
            sources=(
                AccessibleSource(
                    source_id="doc-a",
                    source_type="pdf",
                    display_name="manual.pdf",
                    status="INDEXED",
                ),
            ),
            truncated=False,
        )

    async def get_document_metadata(self, tenant_id, principal_id, doc_id):
        if doc_id != "doc-a":
            raise KeyError("document not found")
        return DocumentMetadataResponse(
            doc_id="doc-a",
            filename="manual.pdf",
            content_type="application/pdf",
            status="INDEXED",
            page_count=None,
            version_hash="a" * 64,
        )

    async def authorize_document_page(self, tenant_id, principal_id, doc_id, page_number):
        if doc_id != "doc-a":
            raise KeyError("document not found")
        if page_number < 1:
            raise ValueError("page_number must be >= 1")
        raise DocumentPageUnavailable("internal persistence detail")

    async def get_csv_schema(self, tenant_id, principal_id, dataset_id):
        if dataset_id != "dataset-a":
            raise KeyError("dataset not found")
        return CsvSchemaResponse(
            dataset_id="dataset-a",
            columns=(
                CsvColumn(name="revenue", data_type="numeric", nullable=True, masked=False),
                CsvColumn(name="email", data_type="text", nullable=True, masked=True),
            ),
            truncated=False,
        )


def _client() -> TestClient:
    app = create_app(
        FakeDocumentService(),  # type: ignore[arg-type]
        lambda: None,
        service_token="internal-secret",
    )
    return TestClient(app)


def _headers() -> dict[str, str]:
    return {
        "Authorization": "Bearer internal-secret",
        "x-rag-tenant-id": "tenant-a",
        "x-rag-principal-id": "user-a",
    }


def test_internal_sources_requires_service_and_verified_identity_headers() -> None:
    client = _client()
    response = client.get(
        "/internal/v1/mcp/sources",
        headers={"Authorization": "Bearer internal-secret"},
    )
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"


def test_internal_sources_uses_delegated_identity_and_bounded_dto() -> None:
    response = _client().get("/internal/v1/mcp/sources?source_type=pdf", headers=_headers())
    assert response.status_code == 200
    assert response.json() == {
        "sources": [
            {
                "source_id": "doc-a",
                "source_type": "pdf",
                "display_name": "manual.pdf",
                "status": "INDEXED",
            }
        ],
        "truncated": False,
    }


def test_internal_metadata_hides_missing_document_as_not_found() -> None:
    response = _client().get(
        "/internal/v1/mcp/documents/missing/metadata", headers=_headers()
    )
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_internal_page_is_fail_closed_without_leaking_persistence_detail() -> None:
    response = _client().get(
        "/internal/v1/mcp/documents/doc-a/pages/1", headers=_headers()
    )
    assert response.status_code == 503
    assert response.json()["code"] == "UNAVAILABLE"
    assert "internal persistence detail" not in response.text


def test_internal_csv_schema_exposes_masked_flags_not_source_values() -> None:
    response = _client().get(
        "/internal/v1/mcp/csv-datasets/dataset-a/schema", headers=_headers()
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["columns"][0]["masked"] is False
    assert payload["columns"][1]["masked"] is True
    assert "email_value" not in response.text
