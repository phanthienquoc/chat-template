from __future__ import annotations

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from rag_query_api.identity import DualCredentialTenantProvider


class FakeAssertionVerifier:
    async def verify(self, token: str):
        if token != "signed-assertion":
            raise ValueError("bad assertion")
        from rag_contracts.auth import TenantContext
        return TenantContext(
            issuer="https://mcp.example",
            subject="user-1",
            tenant_id="tenant-1",
            audience="https://query.example",
            scopes=frozenset({"rag:read"}),
        )


def make_request(headers: list[tuple[bytes, bytes]]) -> Request:
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/query",
        "headers": headers,
        "query_string": b"",
        "server": ("query.example", 443),
        "client": ("127.0.0.1", 1234),
        "scheme": "https",
    })


@pytest.mark.asyncio
async def test_dual_credential_provider_requires_both_credentials():
    provider = DualCredentialTenantProvider(
        service_issuer="https://issuer.example",
        service_audience="https://query.example",
        service_client_id="mcp-server",
        service_jwks_url="https://issuer.example/jwks",
        assertion_verifier=FakeAssertionVerifier(),
    )
    with pytest.raises(HTTPException) as error:
        await provider(make_request([(b"x-rag-identity-assertion", b"signed-assertion")]))
    assert error.value.status_code == 401


def test_bearer_parser_rejects_missing_or_wrong_scheme():
    with pytest.raises(HTTPException):
        DualCredentialTenantProvider._bearer("Basic abc")
    with pytest.raises(HTTPException):
        DualCredentialTenantProvider._bearer(None)
