from __future__ import annotations

from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from rag_contracts.auth import TenantContext
from rag_contracts.settings import get_settings
from rag_core.auth.fastapi import tenant_dependency


class FakeVerifier:
    def verify(self, token: str) -> TenantContext:
        assert token == "valid-token"
        return TenantContext(
            issuer="https://issuer.example",
            subject="user-1",
            tenant_id="tenant-1",
            audience="https://doc.example",
            scopes=frozenset({"rag/query", "rag/unconfigured"}),
        )


def test_fastapi_tenant_dependency_normalizes_configured_cognito_scopes(monkeypatch):
    monkeypatch.setenv("OAUTH_SCOPE_PROVIDER", "cognito")
    monkeypatch.setenv("COGNITO_RESOURCE_SERVER_IDENTIFIER", "rag")
    monkeypatch.setenv("COGNITO_SCOPE_MAPPINGS", '["rag:query=query"]')
    get_settings.cache_clear()
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/documents",
            "headers": [],
            "query_string": b"",
            "server": ("doc.example", 443),
            "client": ("127.0.0.1", 1234),
            "scheme": "https",
        }
    )
    try:
        dependency = tenant_dependency(FakeVerifier())
        context = dependency(
            request,
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token"),
        )
        assert context.scopes == frozenset({"rag:query"})
        assert request.state.tenant_context is context
    finally:
        get_settings.cache_clear()
