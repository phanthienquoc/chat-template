"""Build the dual downstream credentials without forwarding the inbound bearer."""

from __future__ import annotations

from dataclasses import dataclass

from rag_contracts.auth import TenantContext
from rag_contracts.ports.interfaces import ClientCredentialsTokenProvider

from rag_core.auth.identity_assertion import IdentityAssertionSigner


@dataclass(slots=True)
class McpDownstreamAuth:
    token_provider: ClientCredentialsTokenProvider
    signer: IdentityAssertionSigner
    resource: str
    service_scopes: tuple[str, ...] = ("rag:query",)

    async def headers_for(self, tenant: TenantContext) -> dict[str, str]:
        """Return only server-owned service auth plus a signed user assertion."""
        token = await self.token_provider.get_token(self.resource, self.service_scopes)
        assertion = self.signer.sign(tenant)
        return {
            "Authorization": f"Bearer {token.value}",
            "X-RAG-Identity-Assertion": assertion,
        }
