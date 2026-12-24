from __future__ import annotations

import json

import httpx
import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.mcp_http import (
    AccessibleSourcesResponse,
    CsvSchemaResponse,
    DocumentMetadataResponse,
    DocumentPageResponse,
)
from rag_query_api.doc_service_client import (
    DocServiceClient,
    DocServiceUnavailable,
    MAX_REQUEST_BYTES,
)


def tenant() -> TenantContext:
    return TenantContext(
        issuer="https://mcp.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://query.example",
        scopes=frozenset({"rag:read", "rag:query"}),
    )


@pytest.mark.asyncio
async def test_internal_client_sends_only_service_and_verified_identity_headers():
    observed = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        observed["headers"] = request.headers
        observed["url"] = str(request.url)
        return httpx.Response(200, json={"sources": [], "truncated": False})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        result = await client.list_sources(tenant=tenant(), source_type="pdf")

    assert isinstance(result, AccessibleSourcesResponse)
    assert result.sources == ()
    assert observed["headers"]["authorization"] == "Bearer service-secret"
    assert observed["headers"]["x-rag-tenant-id"] == "tenant-1"
    assert observed["headers"]["x-rag-principal-id"] == "user-1"
    assert "user-1" not in observed["headers"].get("authorization", "")
    assert observed["url"] == "https://doc.example/internal/v1/mcp/sources?source_type=pdf"


@pytest.mark.asyncio
async def test_internal_client_rejects_oversized_request_before_network_io():
    async def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be called")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        with pytest.raises(ValueError, match="64 KiB"):
            await client.request_json(
                "POST",
                "/internal/v1/mcp/query",
                tenant=tenant(),
                response_model=AccessibleSourcesResponse,
                payload={"query": "x" * MAX_REQUEST_BYTES},
            )


@pytest.mark.asyncio
async def test_internal_client_fails_closed_on_oversized_response():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b'{"value":"' + b"x" * (256 * 1024) + b'"}')

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        with pytest.raises(DocServiceUnavailable, match="256 KiB"):
            await client.list_sources(tenant=tenant())


@pytest.mark.asyncio
async def test_internal_client_sanitizes_downstream_error_status():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"detail": "private cross-tenant detail"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        with pytest.raises(DocServiceUnavailable, match="404") as error:
            await client.document_metadata(tenant=tenant(), doc_id="doc/private")
        assert "private cross-tenant detail" not in str(error.value)
        assert error.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        {"sources": [], "truncated": False, "internal_debug": "must be rejected"},
        {"truncated": False},
        {
            "sources": [
                {
                    "source_id": f"doc-{index}",
                    "source_type": "pdf",
                    "display_name": "Document",
                    "status": "INDEXED",
                }
                for index in range(501)
            ],
            "truncated": False,
        },
    ],
    ids=["extra-field", "missing-required-field", "over-bound-collection"],
)
async def test_internal_client_rejects_invalid_response_dto(body):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps(body).encode("utf-8"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        with pytest.raises(DocServiceUnavailable, match="invalid response contract"):
            await client.list_sources(tenant=tenant())


@pytest.mark.asyncio
async def test_each_internal_operation_returns_its_strict_response_model():
    responses = {
        "/internal/v1/mcp/sources": {"sources": [], "truncated": False},
        "/internal/v1/mcp/documents/doc-1/metadata": {
            "doc_id": "doc-1",
            "filename": "report.pdf",
            "content_type": "application/pdf",
            "status": "INDEXED",
        },
        "/internal/v1/mcp/documents/doc-1/pages/1": {
            "doc_id": "doc-1",
            "page_number": 1,
            "content_markdown": "Page content",
        },
        "/internal/v1/mcp/csv-datasets/dataset-1/schema": {
            "dataset_id": "dataset-1",
            "columns": [
                {"name": "region", "data_type": "text", "nullable": False, "masked": True}
            ],
        },
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=responses[request.url.path])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        assert isinstance(await client.list_sources(tenant=tenant()), AccessibleSourcesResponse)
        assert isinstance(
            await client.document_metadata(tenant=tenant(), doc_id="doc-1"),
            DocumentMetadataResponse,
        )
        assert isinstance(
            await client.document_page(tenant=tenant(), doc_id="doc-1", page_number=1),
            DocumentPageResponse,
        )
        assert isinstance(
            await client.csv_schema(tenant=tenant(), dataset_id="dataset-1"),
            CsvSchemaResponse,
        )

@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [400, 405, 302], ids=["bad-request", "method-not-allowed", "redirect"])
async def test_internal_client_sanitizes_every_non_2xx_status(status_code: int):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            headers={"location": "https://private.example/redirect?token=secret"},
            json={"detail": "private downstream response body"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DocServiceClient(
            base_url="https://doc.example",
            service_token="service-secret",
            client=http,
        )
        with pytest.raises(DocServiceUnavailable, match=f"HTTP {status_code}") as error:
            await client.document_metadata(tenant=tenant(), doc_id="doc-1")
        assert "private downstream response body" not in str(error.value)
        assert "private.example" not in str(error.value)
        assert "token=secret" not in str(error.value)
