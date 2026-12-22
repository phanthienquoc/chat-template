"""Configured MCP Streamable HTTP entrypoint."""

from __future__ import annotations

from typing import cast

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP

from rag_contracts.cognito_scopes import configured_cognito_scope_mapper
from rag_contracts.settings import get_settings
from rag_clients.auth.client_credentials import ClientCredentialsConfig, ClientCredentialsTokenProvider
from rag_core.auth.identity_assertion import IdentityAssertionConfig, IdentityAssertionSigner
from rag_core.auth.jwt_verifier import JwtVerifier
from rag_mcp_server.app import ProtectedResourceConfig, create_mcp_app
from rag_mcp_server.audit_backend import AuditedMcpBackend
from rag_mcp_server.capabilities import McpBackend, McpCapabilities, UnavailableMcpBackend
from rag_mcp_server.downstream_auth import McpDownstreamAuth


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
    scope_mapper = configured_cognito_scope_mapper(
        settings.oauth_scope_provider,
        settings.cognito_resource_server_identifier,
        settings.cognito_scope_mappings,
    )
    verifier = JwtVerifier(
        issuer=issuer_url,
        audience=resource_url,
        jwks_url=settings.oauth_jwks_url or "",
        scope_mapper=scope_mapper,
    )
    mcp = FastMCP("RAG Knowledge Server", stateless_http=True)
    backend = AuditedMcpBackend(UnavailableMcpBackend())
    McpCapabilities(cast(McpBackend, backend)).register(mcp)
    mcp_asgi_app = mcp.streamable_http_app()
    app = create_mcp_app(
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

    delegation_values = (
        settings.query_api_resource_url,
        settings.service_token_endpoint,
        settings.service_token_client_id,
        settings.service_token_client_secret,
        settings.identity_assertion_issuer,
        settings.identity_assertion_actor,
        settings.identity_assertion_signing_kid,
        settings.identity_assertion_signing_key_pem,
    )
    if settings.app_env in {"stg", "prod"} and any(value is None for value in delegation_values):
        raise RuntimeError("F7.3 downstream Client Credentials and identity signer settings are required")
    if all(value is not None for value in delegation_values):
        token_provider = ClientCredentialsTokenProvider(
            ClientCredentialsConfig(
                token_endpoint=settings.service_token_endpoint or "",
                client_id=settings.service_token_client_id or "",
                client_secret=settings.service_token_client_secret.get_secret_value(),
                auth_method=settings.service_token_client_auth_method,
                safety_skew_seconds=settings.service_token_safety_skew_seconds,
            ),
        )
        signer = IdentityAssertionSigner(
            IdentityAssertionConfig(
                issuer=settings.identity_assertion_issuer or "",
                audience=settings.query_api_resource_url or "",
                actor_subject=settings.identity_assertion_actor or "mcp-server",
                key_id=settings.identity_assertion_signing_kid or "",
                private_key_pem=settings.identity_assertion_signing_key_pem.get_secret_value(),
                allowed_user_scopes=frozenset(settings.identity_assertion_allowed_scopes),
                lifetime_seconds=settings.identity_assertion_lifetime_seconds,
            )
        )
        app.state.downstream_auth = McpDownstreamAuth(
            token_provider=token_provider,
            signer=signer,
            resource=settings.query_api_resource_url or "",
            service_scopes=settings.service_token_scopes,
        )
        app.add_event_handler("shutdown", token_provider.aclose)
    else:
        app.state.downstream_auth = None
    return app


app = build_app()
