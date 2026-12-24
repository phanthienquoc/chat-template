"""HTTP API for document upload, ACL and ingestion lifecycle."""

from __future__ import annotations

import secrets
from collections.abc import Callable

from fastapi import Body, Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob
from rag_contracts.models import AclUpdate, DocumentIngestContext, UploadRequest, UploadUrl
from rag_contracts.mcp_http import (
    AccessibleSourcesResponse,
    DownstreamError,
    CsvSchemaResponse,
    DocumentMetadataResponse,
)
from rag_contracts.events import SourceType
from rag_contracts.ports.document_repository import CsvSchemaUnavailable
from rag_contracts.ports.document_repository import DocumentVersionUnavailable
from rag_contracts.ports.errors import ProviderUnavailable
from rag_core.auth.fastapi import require_scope
from rag_core.observability import RequestContextMiddleware
from rag_doc_service.service import DocumentPageUnavailable, DocumentService


def create_app(
    service: DocumentService,
    tenant_provider: Callable[..., TenantContext],
    *,
    service_token: str | None = None,
) -> FastAPI:
    app = FastAPI(title="RAG Document Service", version="1.0.0")
    app.state.document_service = service

    def require_internal(request: Request) -> None:
        if not service_token:
            raise HTTPException(status_code=503, detail="Internal service authentication is not configured")
        expected = f"Bearer {service_token}"
        supplied = request.headers.get("Authorization", "")
        if not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=401,
                detail="Internal service token required",
                headers={"WWW-Authenticate": "Bearer"},
            )
    def require_internal_identity(request: Request) -> tuple[str, str]:
        require_internal(request)
        tenant_id = request.headers.get("x-rag-tenant-id", "")
        principal_id = request.headers.get("x-rag-principal-id", "")
        if (
            not tenant_id or not principal_id
            or len(tenant_id) > 128 or len(principal_id) > 128
            or tenant_id.strip() != tenant_id or principal_id.strip() != principal_id
        ):
            raise HTTPException(status_code=401, detail="Verified internal identity required")
        return tenant_id, principal_id

    def downstream_error(
        status_code: int, code: str, message: str, *, retryable: bool = False
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status_code,
            content=DownstreamError(
                code=code, message=message, retryable=retryable
            ).model_dump(mode="json"),
        )

    @app.exception_handler(HTTPException)
    async def internal_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        if not request.url.path.startswith("/internal/"):
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers,
            )
        mapping = {
            401: ("UNAUTHENTICATED", "Internal authentication failed", False),
            403: ("FORBIDDEN", "Operation is not permitted", False),
            404: ("NOT_FOUND", "Resource not found", False),
            409: ("CONFLICT", "Request conflicts with current state", False),
            422: ("INVALID_ARGUMENT", "Request arguments are invalid", False),
            429: ("RATE_LIMITED", "Request rate limit exceeded", True),
            503: ("UNAVAILABLE", "Internal service is unavailable", True),
        }
        code, message, retryable = mapping.get(
            exc.status_code, ("INTERNAL", "Internal request failed", False)
        )
        return downstream_error(exc.status_code, code, message, retryable=retryable)

    @app.exception_handler(RequestValidationError)
    async def internal_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        if request.url.path.startswith("/internal/"):
            return downstream_error(
                422, "INVALID_ARGUMENT", "Request arguments are invalid"
            )
        return JSONResponse(status_code=422, content={"detail": "Request validation failed"})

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
        except ProviderUnavailable as exc:
            raise HTTPException(status_code=503, detail="Object storage is unavailable") from exc
        except DocumentVersionUnavailable as exc:
            raise HTTPException(status_code=503, detail="Document version is temporarily unavailable") from exc

    @app.post("/v1/documents/{document_id}/complete", response_model=IngestJob)
    async def complete_upload(
        document_id: str,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> IngestJob:
        require_scope(tenant, "rag:write")
        try:
            return await service.complete_upload(document_id, tenant=tenant)
        except DocumentVersionUnavailable as exc:
            raise HTTPException(status_code=503, detail="Document version is temporarily unavailable") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="Document operation is not permitted") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProviderUnavailable as exc:
            raise HTTPException(status_code=503, detail="Storage or queue is unavailable") from exc

    @app.get("/v1/documents/{document_id}/status")
    async def get_status(
        document_id: str,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> dict[str, str]:
        require_scope(tenant, "rag:read")
        try:
            current = await service.get_status(document_id, tenant=tenant)
        except DocumentVersionUnavailable as exc:
            raise HTTPException(status_code=503, detail="Document version is temporarily unavailable") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return {"document_id": document_id, "status": current.value}

    @app.put("/v1/documents/{document_id}/acl")
    async def update_acl(
        document_id: str,
        update: AclUpdate,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> dict[str, int]:
        require_scope(tenant, "rag:write")
        try:
            acl_revision, acl_version = await service.update_acl(document_id, update, tenant=tenant)
        except DocumentVersionUnavailable as exc:
            raise HTTPException(status_code=503, detail="Document version is temporarily unavailable") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="Document ACL update is not permitted") from exc
        return {"acl_revision": acl_revision, "acl_version": acl_version}

    @app.get("/internal/v1/tenants/{tenant_id}/principals/{principal_id}/acl")
    async def resolve_acl(
        tenant_id: str, principal_id: str, request: Request
    ) -> dict[str, object]:
        require_internal(request)
        snapshot = await service.resolve_acl(tenant_id, principal_id)
        return {"groups": sorted(snapshot.groups), "acl_version": snapshot.acl_version}

    @app.put(
        "/internal/v1/tenants/{tenant_id}/principals/{principal_id}/groups"
    )
    async def set_principal_groups(
        tenant_id: str,
        principal_id: str,
        request: Request,
        groups: list[str] = Body(...),
    ) -> dict[str, int]:
        require_internal(request)
        try:
            version = await service.set_principal_groups(
                tenant_id, principal_id, tuple(groups)
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"acl_version": version}

    @app.get(
        "/internal/v1/tenants/{tenant_id}/principals/{principal_id}"
        "/documents/{document_id}/access"
    )
    async def check_document_access(
        tenant_id: str, principal_id: str, document_id: str, request: Request
    ) -> dict[str, bool]:
        require_internal(request)
        return {"allowed": await service.can_access(tenant_id, principal_id, document_id)}

    @app.get(
        "/internal/v1/tenants/{tenant_id}/documents/{document_id}/ingest-context",
        response_model=DocumentIngestContext,
    )
    async def get_ingest_context(
        tenant_id: str, document_id: str, request: Request
    ) -> DocumentIngestContext:
        require_internal(request)
        try:
            return await service.get_ingest_context(tenant_id, document_id)
        except DocumentVersionUnavailable as exc:
            raise HTTPException(status_code=503, detail="Document version is temporarily unavailable") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.get(
        "/internal/v1/mcp/sources",
        response_model=AccessibleSourcesResponse,
    )
    async def list_mcp_sources(
        request: Request,
        source_type: SourceType | None = None,
    ) -> AccessibleSourcesResponse | JSONResponse:
        tenant_id, principal_id = require_internal_identity(request)
        try:
            return await service.list_accessible_sources(
                tenant_id, principal_id, source_type=source_type
            )
        except DocumentVersionUnavailable:
            return downstream_error(503, "UNAVAILABLE", "Document metadata is temporarily unavailable", retryable=True)
        except Exception:
            return downstream_error(503, "UNAVAILABLE", "Source listing is temporarily unavailable", retryable=True)

    @app.get(
        "/internal/v1/mcp/documents/{doc_id}/metadata",
        response_model=DocumentMetadataResponse,
    )
    async def get_mcp_document_metadata(
        doc_id: str, request: Request
    ) -> DocumentMetadataResponse | JSONResponse:
        tenant_id, principal_id = require_internal_identity(request)
        try:
            return await service.get_document_metadata(tenant_id, principal_id, doc_id)
        except KeyError:
            return downstream_error(404, "NOT_FOUND", "Document not found")
        except DocumentVersionUnavailable:
            return downstream_error(503, "UNAVAILABLE", "Document metadata is temporarily unavailable", retryable=True)
        except Exception:
            return downstream_error(503, "UNAVAILABLE", "Document metadata is temporarily unavailable", retryable=True)

    @app.get("/internal/v1/mcp/documents/{doc_id}/pages/{page_number}")
    async def get_mcp_document_page(
        doc_id: str, page_number: int, request: Request
    ) -> JSONResponse:
        tenant_id, principal_id = require_internal_identity(request)
        try:
            await service.authorize_document_page(
                tenant_id, principal_id, doc_id, page_number
            )
        except KeyError:
            return downstream_error(404, "NOT_FOUND", "Document not found")
        except ValueError:
            return downstream_error(422, "INVALID_ARGUMENT", "page_number must be >= 1")
        except DocumentPageUnavailable:
            return downstream_error(503, "UNAVAILABLE", "Document page content is unavailable", retryable=True)
        except DocumentVersionUnavailable:
            return downstream_error(503, "UNAVAILABLE", "Document page content is unavailable", retryable=True)
        except Exception:
            return downstream_error(503, "UNAVAILABLE", "Document page content is unavailable", retryable=True)
        return downstream_error(503, "UNAVAILABLE", "Document page content is unavailable", retryable=True)

    @app.get(
        "/internal/v1/mcp/csv-datasets/{dataset_id}/schema",
        response_model=CsvSchemaResponse,
    )
    async def get_mcp_csv_schema(
        dataset_id: str, request: Request
    ) -> CsvSchemaResponse | JSONResponse:
        tenant_id, principal_id = require_internal_identity(request)
        try:
            return await service.get_csv_schema(tenant_id, principal_id, dataset_id)
        except KeyError:
            return downstream_error(404, "NOT_FOUND", "CSV dataset not found")
        except CsvSchemaUnavailable:
            return downstream_error(503, "UNAVAILABLE", "CSV schema is temporarily unavailable", retryable=True)
        except DocumentVersionUnavailable:
            return downstream_error(503, "UNAVAILABLE", "CSV schema is temporarily unavailable", retryable=True)
        except Exception:
            return downstream_error(503, "UNAVAILABLE", "CSV schema is temporarily unavailable", retryable=True)

    app.add_middleware(RequestContextMiddleware)
    return app
