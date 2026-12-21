"""HTTP API for document upload and ingestion lifecycle."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, FastAPI, HTTPException, status

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob
from rag_contracts.models import UploadRequest, UploadUrl
from rag_core.auth.fastapi import require_scope
from rag_doc_service.service import DocumentService


def create_app(
    service: DocumentService,
    tenant_provider: Callable[..., TenantContext],
) -> FastAPI:
    app = FastAPI(title="RAG Document Service", version="1.0.0")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/v1/documents/uploads",
        response_model=UploadUrl,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_upload(
        request: UploadRequest,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> UploadUrl:
        require_scope(tenant, "rag:write")
        try:
            return await service.create_upload(request, tenant=tenant)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/v1/documents/{document_id}/complete", response_model=IngestJob)
    async def complete_upload(
        document_id: str,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> IngestJob:
        require_scope(tenant, "rag:write")
        try:
            return await service.complete_upload(document_id, tenant=tenant)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.get("/v1/documents/{document_id}/status")
    async def get_status(
        document_id: str,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> dict[str, str]:
        require_scope(tenant, "rag:read")
        try:
            current = service.get_status(document_id, tenant=tenant)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return {"document_id": document_id, "status": current.value}

    return app
