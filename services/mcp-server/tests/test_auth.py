from __future__ import annotations

import json

import pytest
from jwt.exceptions import InvalidTokenError

from rag_contracts.auth import TenantContext
from rag_core.auth.jwt_verifier import JwksUnavailable
from rag_mcp_server.app import ProtectedResourceConfig, create_mcp_app


RESOURCE = "https://rag.example.com"
METADATA = "https://rag.example.com/.well-known/oauth-protected-resource"
AUTH_SERVER = "https://auth.example.com"


class StubVerifier:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.tokens = []

    def verify(self, token):
        self.tokens.append(token)
        if self.error:
            raise self.error
        return self.result


class EchoAsgi:
    async def __call__(self, scope, receive, send):
        body = json.dumps(
            {"tenant_id": scope["state"]["tenant_context"].tenant_id}
        ).encode()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})


def config():
    return ProtectedResourceConfig(
        resource_url=RESOURCE,
        resource_metadata_url=METADATA,
        authorization_server_url=AUTH_SERVER,
    )


def context(scopes=frozenset({"rag:read"})):
    return TenantContext(
        issuer=AUTH_SERVER,
        subject="user-1",
        tenant_id="tenant-1",
        audience=RESOURCE,
        scopes=scopes,
    )


@pytest.mark.asyncio
async def test_protected_resource_metadata_matches_rfc9728_shape():
    verifier = StubVerifier(result=context())
    app = create_mcp_app(EchoAsgi(), verifier=verifier, config=config())

    async with app.router.lifespan_context(app):
        from httpx import ASGITransport, AsyncClient

        async with AsyncClient(transport=ASGITransport(app=app), base_url=RESOURCE) as client:
            response = await client.get("/.well-known/oauth-protected-resource")

    assert response.status_code == 200
    assert response.json() == {
        "resource": RESOURCE,
        "authorization_servers": [AUTH_SERVER],
        "scopes_supported": ["rag:read"],
        "bearer_methods_supported": ["header"],
    }


@pytest.mark.asyncio
async def test_missing_bearer_returns_resource_metadata_challenge():
    app = create_mcp_app(EchoAsgi(), verifier=StubVerifier(result=context()), config=config())

    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url=RESOURCE) as client:
        response = await client.post("/mcp")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == (
        f'Bearer resource_metadata="{METADATA}", scope="rag:read"'
    )


@pytest.mark.asyncio
async def test_valid_bearer_attaches_verified_tenant_context_to_mcp_scope():
    verifier = StubVerifier(result=context())
    app = create_mcp_app(EchoAsgi(), verifier=verifier, config=config())

    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url=RESOURCE) as client:
        response = await client.post("/mcp", headers={"Authorization": "Bearer signed-token"})

    assert response.status_code == 200
    assert response.json() == {"tenant_id": "tenant-1"}
    assert verifier.tokens == ["signed-token"]


@pytest.mark.asyncio
async def test_invalid_token_returns_401_with_metadata_challenge():
    verifier = StubVerifier(error=InvalidTokenError("bad signature"))
    app = create_mcp_app(EchoAsgi(), verifier=verifier, config=config())

    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url=RESOURCE) as client:
        response = await client.post("/mcp", headers={"Authorization": "Bearer invalid"})

    assert response.status_code == 401
    assert "resource_metadata" in response.headers["www-authenticate"]


@pytest.mark.asyncio
async def test_jwks_outage_returns_503_not_invalid_token():
    verifier = StubVerifier(error=JwksUnavailable("offline"))
    app = create_mcp_app(EchoAsgi(), verifier=verifier, config=config())

    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url=RESOURCE) as client:
        response = await client.post("/mcp", headers={"Authorization": "Bearer token"})

    assert response.status_code == 503


@pytest.mark.asyncio
async def test_missing_scope_is_forbidden():
    app = create_mcp_app(
        EchoAsgi(),
        verifier=StubVerifier(result=context(frozenset({"rag:other"}))),
        config=config(),
    )

    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url=RESOURCE) as client:
        response = await client.post("/mcp", headers={"Authorization": "Bearer token"})

    assert response.status_code == 403


def test_resource_urls_must_be_https_and_required_scope_advertised():
    with pytest.raises(ValueError):
        ProtectedResourceConfig(
            resource_url="http://rag.example.com",
            resource_metadata_url=METADATA,
            authorization_server_url=AUTH_SERVER,
        )
    with pytest.raises(ValueError):
        ProtectedResourceConfig(
            resource_url=RESOURCE,
            resource_metadata_url=METADATA,
            authorization_server_url=AUTH_SERVER,
            supported_scopes=("rag:other",),
        )
