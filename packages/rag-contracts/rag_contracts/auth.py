"""Authenticated tenant context. Tenant identity must come from verified claims."""

from __future__ import annotations

from pydantic import Field

from rag_contracts.models import ContractModel


class TenantContext(ContractModel):
    issuer: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    audience: str = Field(min_length=1)
    scopes: frozenset[str] = frozenset()
    groups: frozenset[str] = frozenset()
    acl_version: int = Field(default=0, ge=0)

    def require_scope(self, scope: str) -> None:
        if scope not in self.scopes:
            raise PermissionError(f"Missing required scope: {scope}")
