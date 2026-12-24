from __future__ import annotations

import httpx
import pytest

from rag_contracts.auth import TenantContext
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

    assert result == {"sources": [], "truncated": False}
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
