"""Configured MCP Streamable HTTP entrypoint."""

from __future__ import annotations

from typing import cast

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP

from rag_contracts.settings import get_settings
from rag_core.auth.jwt_verifier import JwtVerifier
from rag_mcp_server.app import ProtectedResourceConfig, create_mcp_app
from rag_mcp_server.audit_backend import AuditedMcpBackend
from rag_mcp_server.capabilities import McpBackend, McpCapabilities, UnavailableMcpBackend


def build_app() -> FastAPI:
    settings = get_settings()
    required = {
        "OAUTH_ISSUER": settings.oauth_issuer,
        "OAUTH_JWKS_URL": settings.oauth_jwks_url,
        "MCP_RESOURCE_URL": settings.mcp_resource_url,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing required MCP server settings: {', '.join(missing)}")

    resource_url = (settings.mcp_resource_url or "").rstrip("/")
    issuer_url = (settings.oauth_issuer or "").rstrip("/")
    verifier = JwtVerifier(
        issuer=issuer_url,
        audience=resource_url,
        jwks_url=settings.oauth_jwks_url or "",
    )
    mcp = FastMCP("RAG Knowledge Server", stateless_http=True)
    backend = AuditedMcpBackend(UnavailableMcpBackend())
    McpCapabilities(cast(McpBackend, backend)).register(mcp)
    mcp_asgi_app = mcp.streamable_http_app()
    return create_mcp_app(
        mcp_asgi_app,
        verifier=verifier,
        config=ProtectedResourceConfig(
            resource_url=resource_url,
            resource_metadata_url=(
                resource_url + "/.well-known/oauth-protected-resource"
            ),
            authorization_server_url=issuer_url,
        ),
        session_manager=mcp.session_manager,
    )


app = build_app()
