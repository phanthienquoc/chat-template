"""OAuth protected-resource metadata and authenticated MCP ASGI mounting."""

from __future__ import annotations

import json
from collections.abc import AsyncContextManager, AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import FastAPI
from jwt.exceptions import InvalidTokenError
from starlette.types import ASGIApp, Receive, Scope, Send

from rag_contracts.auth import TenantContext
from rag_core.auth.jwt_verifier import JwksUnavailable
from rag_core.observability import RequestContextMiddleware


class TokenVerifier(Protocol):
    def verify(self, token: str) -> TenantContext: ...


class McpSessionManager(Protocol):
    def run(self) -> AsyncContextManager[None]: ...


@dataclass(frozen=True, slots=True)
class ProtectedResourceConfig:
    """Public OAuth resource metadata for one canonical MCP server URL."""

    resource_url: str
    resource_metadata_url: str
    authorization_server_url: str
    supported_scopes: tuple[str, ...] = ("rag:read",)
    required_scope: str = "rag:read"

    def __post_init__(self) -> None:
        urls = (
            self.resource_url,
            self.resource_metadata_url,
            self.authorization_server_url,
        )
        if not all(value.startswith("https://") for value in urls):
            raise ValueError("OAuth resource and authorization URLs must use HTTPS")
        if not self.supported_scopes or self.required_scope not in self.supported_scopes:
            raise ValueError("required_scope must be included in supported_scopes")


class BearerAuthMiddleware:
    """ASGI middleware that validates bearer tokens before MCP requests."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        verifier: TokenVerifier,
        config: ProtectedResourceConfig,
    ) -> None:
        self.app = app
        self.verifier = verifier
        self.config = config

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        scheme, _, token = authorization.partition(" ")
        if scheme.casefold() != "bearer" or not token.strip():
            await self._respond(
                send, 401, {"detail": "Bearer token required"}, self._challenge()
            )
            return

        try:
            tenant = self.verifier.verify(token.strip())
        except JwksUnavailable:
            await self._respond(
                send, 503, {"detail": "OAuth issuer signing keys are unavailable"}
            )
            return
        except InvalidTokenError:
            await self._respond(
                send, 401, {"detail": "Invalid access token"}, self._challenge()
            )
            return

        if self.config.required_scope not in tenant.scopes:
            await self._respond(
                send,
                403,
                {"detail": f"Missing required scope: {self.config.required_scope}"},
            )
            return

        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["tenant_context"] = tenant
        await self.app(scope, receive, send)

    def _challenge(self) -> list[tuple[bytes, bytes]]:
        value = (
            'Bearer resource_metadata="'
            + self.config.resource_metadata_url
            + '", scope="'
            + self.config.required_scope
            + '"'
        )
        return [(b"www-authenticate", value.encode("ascii"))]

    @staticmethod
    async def _respond(
        send: Send,
        status_code: int,
        payload: dict[str, str],
        headers: Iterable[tuple[bytes, bytes]] = (),
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        response_headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            *headers,
        ]
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": response_headers,
            }
        )
        await send({"type": "http.response.body", "body": body})


def create_mcp_app(
    mcp_asgi_app: ASGIApp,
    *,
    verifier: TokenVerifier,
    config: ProtectedResourceConfig,
    session_manager: McpSessionManager,
) -> FastAPI:
    """Expose RFC 9728 metadata and a protected Streamable HTTP MCP endpoint.

    The host application owns the SDK session-manager lifespan because ASGI
    mounted sub-app lifespans are not entered by FastAPI.
    """

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with session_manager.run():
            yield

    app = FastAPI(title="RAG MCP Server", version="1.0.0", lifespan=lifespan)
    authenticated_mcp_app = BearerAuthMiddleware(
        mcp_asgi_app,
        verifier=verifier,
        config=config,
    )

    @app.get("/.well-known/oauth-protected-resource")
    async def protected_resource_metadata() -> dict[str, Any]:
        return {
            "resource": config.resource_url,
            "authorization_servers": [config.authorization_server_url],
            "scopes_supported": list(config.supported_scopes),
            "bearer_methods_supported": ["header"],
        }

    # The SDK app already exposes its endpoint at /mcp. Mount at root to avoid
    # accidentally publishing /mcp/mcp. Keep the public metadata route first.
    app.mount("/", authenticated_mcp_app)
    app.add_middleware(RequestContextMiddleware)
    return app
