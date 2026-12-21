"""Authenticated worker client for trusted document ingest context."""

from __future__ import annotations

from urllib.parse import quote

import httpx

from rag_contracts.models import DocumentIngestContext


class DocServiceContextResolver:
    def __init__(
        self,
        *,
        base_url: str,
        service_token: str,
        client: httpx.AsyncClient,
    ) -> None:
        if not base_url.startswith(("https://", "http://")):
            raise ValueError("doc-service base URL must be absolute HTTP(S)")
        if not service_token:
            raise ValueError("internal service token is required")
        self.base_url = base_url.rstrip("/")
        self.service_token = service_token
        self.client = client

    async def resolve(self, tenant_id: str, doc_id: str) -> DocumentIngestContext:
        url = (
            f"{self.base_url}/internal/v1/tenants/{quote(tenant_id, safe='')}"
            f"/documents/{quote(doc_id, safe='')}/ingest-context"
        )
        response = await self.client.get(
            url,
            headers={"Authorization": f"Bearer {self.service_token}"},
            timeout=5.0,
        )
        response.raise_for_status()
        context = DocumentIngestContext.model_validate(response.json())
        if context.tenant_id != tenant_id or context.doc_id != doc_id:
            raise ValueError("doc-service returned a context for a different tenant or document")
        return context
