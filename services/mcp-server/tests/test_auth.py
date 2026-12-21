from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from jwt.exceptions import InvalidTokenError

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from rag_contracts.auth import TenantContext
from rag_core.auth.jwt_verifier import JwksUnavailable
from rag_mcp_server.app import ProtectedResourceConfig, create_mcp_app


RESOURCE = "https://rag.example.com"
METADATA = "https://rag.example.com/.well-known/oauth-protected-resource"
AUTH_SERVER = "https://auth.example.com"


class StubVerifier:
    def __init__(
        self,
        result: TenantContext | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.tokens: list[str] = []

    def verify(self, token: str) -> TenantContext:
        self.tokens.append(token)
        if self.error is not None:
            raise self.error
        if self.result is None:
            raise AssertionError("test verifier requires a result")
        return self.result


class StubSessionManager:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False

    @asynccontextmanager
    async def run(self) -> AsyncIterator[None]:
        self.started = True
        try:
            yield
        finally:
            self.stopped = True


class EchoAsgi:
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        body = json.dumps(
            {"tenant_id": scope["state"]["tenant_context"].tenant_id}
        ).encode()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})


def config() -> ProtectedResourceConfig:
    return ProtectedResourceConfig(
        resource_url=RESOURCE,
        resource_metadata_url=METADATA,
        authorization_server_url=AUTH_SERVER,
    )


def context(scopes: frozenset[str] = frozenset({"rag:read"})) -> TenantContext:
    return TenantContext(
        issuer=AUTH_SERVER,
        subject="user-1",
        tenant_id="tenant-1",
        audience=RESOURCE,
        scopes=scopes,
    )


async def request(
    app: ASGIApp,
    path: str,
    *,
    method: str = "GET",
    headers: tuple[tuple[bytes, bytes], ...] = (),
) -> tuple[int, dict[bytes, bytes], bytes]:
    messages: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        messages.append(message)

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": list(headers),
        "server": ("rag.example.com", 443),
        "client": ("127.0.0.1", 12345),
    }
    await app(scope, receive, send)
    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return start["status"], dict(start["headers"]), body


@pytest.mark.asyncio
async def test_protected_resource_metadata_matches_rfc9728_shape() -> None:
    app = create_mcp_app(
        EchoAsgi(),
        verifier=StubVerifier(result=context()),
        config=config(),
        session_manager=StubSessionManager(),
    )
    status, _, body = await request(app, "/.well-known/oauth-protected-resource")

    assert status == 200
    assert json.loads(body) == {
        "resource": RESOURCE,
        "authorization_servers": [AUTH_SERVER],
        "scopes_supported": ["rag:read"],
        "bearer_methods_supported": ["header"],
    }


@pytest.mark.asyncio
async def test_missing_bearer_returns_resource_metadata_challenge() -> None:
    app = create_mcp_app(\n        EchoAsgi(),\n        verifier=StubVerifier(result=context()),\n        config=config(),\n        session_manager=StubSessionManager(),\n    )
    status, headers, _ = await request(app, "/mcp", method="POST")

    assert status == 401
    assert headers[b"www-authenticate"] == (
        f'Bearer resource_metadata="{METADATA}", scope="rag:read"'.encode()
    )


@pytest.mark.asyncio
async def test_valid_bearer_attaches_verified_tenant_context_to_mcp_scope() -> None:
    verifier = StubVerifier(result=context())
    app = create_mcp_app(\n        EchoAsgi(),\n        verifier=verifier,\n        config=config(),\n        session_manager=StubSessionManager(),\n    )
    status, _, body = await request(
        app,
        "/mcp",
        method="POST",
        headers=((b"authorization", b"Bearer signed-token"),),
    )

    assert status == 200
    assert json.loads(body) == {"tenant_id": "tenant-1"}
    assert verifier.tokens == ["signed-token"]


@pytest.mark.asyncio
async def test_invalid_token_returns_401_with_metadata_challenge() -> None:
    verifier = StubVerifier(error=InvalidTokenError("bad signature"))
    app = create_mcp_app(EchoAsgi(), verifier=verifier, config=config())
    status, headers, _ = await request(
        app,
        "/mcp",
        method="POST",
        headers=((b"authorization", b"Bearer invalid"),),
    )

    assert status == 401
    assert b"resource_metadata" in headers[b"www-authenticate"]


@pytest.mark.asyncio
async def test_jwks_outage_returns_503_not_invalid_token() -> None:
    verifier = StubVerifier(error=JwksUnavailable("offline"))
    app = create_mcp_app(EchoAsgi(), verifier=verifier, config=config())
    status, _, _ = await request(
        app,
        "/mcp",
        method="POST",
        headers=((b"authorization", b"Bearer token"),),
    )

    assert status == 503


@pytest.mark.asyncio
async def test_missing_scope_is_forbidden() -> None:
    app = create_mcp_app(
        EchoAsgi(),
        verifier=StubVerifier(result=context(frozenset({"rag:other"}))),
        config=config(),
    )
    status, _, _ = await request(
        app,
        "/mcp",
        method="POST",
        headers=((b"authorization", b"Bearer token"),),
    )

    assert status == 403


def test_resource_urls_must_be_https_and_required_scope_advertised() -> None:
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


@pytest.mark.asyncio
async def test_host_lifespan_starts_and_stops_mcp_session_manager() -> None:
    manager = StubSessionManager()
    app = create_mcp_app(
        EchoAsgi(),
        verifier=StubVerifier(result=context()),
        config=config(),
        session_manager=manager,
    )

    async with app.router.lifespan_context(app):
        assert manager.started is True
        assert manager.stopped is False

    assert manager.stopped is True
