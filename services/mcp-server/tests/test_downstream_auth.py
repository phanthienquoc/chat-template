from __future__ import annotations

from rag_contracts.auth import TenantContext
from rag_clients.auth.client_credentials import AccessToken
from rag_mcp_server.downstream_auth import McpDownstreamAuth


class FakeTokenProvider:
    async def get_token(self, resource, scopes):
        assert resource == "https://query.example"
        assert scopes == ("rag:query",)
        return AccessToken(value="service-token", token_type="Bearer", expires_in=60)


class FakeSigner:
    def sign(self, tenant):
        assert tenant.subject == "user-1"
        return "signed-user-assertion"


async def test_downstream_headers_use_service_token_and_separate_assertion_only():
    tenant = TenantContext(
        issuer="https://oauth.example", subject="user-1", tenant_id="tenant-1",
        audience="https://mcp.example", scopes=frozenset({"rag:read"}),
    )
    auth = McpDownstreamAuth(
        token_provider=FakeTokenProvider(), signer=FakeSigner(),
        resource="https://query.example",
    )
    headers = await auth.headers_for(tenant)
    assert headers == {
        "Authorization": "Bearer service-token",
        "X-RAG-Identity-Assertion": "signed-user-assertion",
    }
    assert "Cookie" not in headers
    assert "X-User-Authorization" not in headers
