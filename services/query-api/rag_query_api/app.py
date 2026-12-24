"""Public SSE query and authenticated, typed internal MCP HTTP boundary."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, AsyncIterator, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from rag_contracts.auth import TenantContext
from rag_contracts.mcp_http import (
    AccessibleSourcesResponse,
    CsvSchemaResponse,
    CsvSemanticQueryRequest,
    CsvSqlQueryRequest,
    CsvSqlQueryResponse,
    DocumentMetadataResponse,
    DocumentPageResponse,
    DownstreamError,
    PdfSearchRequest,
)
from rag_contracts.models import McpSearchOutput, QueryRequest, RetrievedItem
from rag_contracts.ports.errors import (
    ContentBlocked,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
)
from rag_core.auth.fastapi import require_scope
from rag_core.observability import RequestContextMiddleware, emit_audit_event
from rag_query_api.doc_service_client import DocServiceClient, DocServiceUnavailable
from rag_query_api.service import RagQueryService


def _sse(event: str, payload: Any) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\\ndata: {data}\\n\\n"


def _downstream_error(
    status_code: int, code: str, message: str, *, retryable: bool = False
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=DownstreamError(
            code=code, message=message, retryable=retryable
        ).model_dump(mode="json"),
    )


def _bounded_search_items(items: list[RetrievedItem], limit: int) -> tuple[tuple[RetrievedItem, ...], bool]:
    selected = items[:limit]
    truncated = len(items) > limit or (limit == 50 and len(items) == 50)
    bounded: list[RetrievedItem] = []
    for item in selected:
        content = item.content[:4096]
        truncated = truncated or len(content) != len(item.content)
        bounded.append(RetrievedItem(citation=item.citation, score=item.score, content=content))
    return tuple(bounded), truncated


def create_app(
    service: RagQueryService,
    tenant_provider: Callable[..., TenantContext],
    *,
    internal_tenant_provider: Callable[..., TenantContext] | None = None,
    doc_service_client: DocServiceClient | None = None,
) -> FastAPI:
    app = FastAPI(title="RAG Query API", version="1.0.0")
    app.state.internal_tenant_provider = internal_tenant_provider
    app.state.doc_service_client = doc_service_client

    @app.middleware("http")
    async def enforce_internal_body_limit(request: Request, call_next):
        if not request.url.path.startswith("/internal/v1/mcp/"):
            return await call_next(request)
        chunks: list[bytes] = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 64 * 1024:
                return _downstream_error(
                    422, "INVALID_ARGUMENT", "Request body exceeds 64 KiB"
                )
            chunks.append(chunk)
        body = b"".join(chunks)
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.request", "body": b"", "more_body": False}
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        request._receive = receive
        return await call_next(request)

    @app.exception_handler(HTTPException)
    async def map_internal_http_error(request: Request, exc: HTTPException):
        if not request.url.path.startswith("/internal/v1/mcp/"):
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers,
            )
        mapping = {
            401: ("UNAUTHENTICATED", "Authentication is required", False),
            403: ("FORBIDDEN", "The operation is not permitted", False),
            404: ("NOT_FOUND", "The requested resource was not found", False),
            409: ("CONFLICT", "The request conflicts with current state", False),
            422: ("INVALID_ARGUMENT", "The request is invalid", False),
            429: ("RATE_LIMITED", "The tenant request quota was exceeded", True),
            503: ("UNAVAILABLE", "A required service is unavailable", True),
        }
        code, message, retryable = mapping.get(
            exc.status_code, ("INTERNAL", "The request could not be completed", False)
        )
        return _downstream_error(exc.status_code, code, message, retryable=retryable)

    async def internal_tenant(
        tenant: TenantContext = Depends(internal_tenant_provider)
        if internal_tenant_provider is not None
        else None,
    ) -> TenantContext:
        if tenant is None:
            raise HTTPException(status_code=503, detail="Internal authentication is unavailable")
        return tenant

    def require_doc_client() -> DocServiceClient:
        if doc_service_client is None:
            raise HTTPException(status_code=503, detail="Document service is unavailable")
        return doc_service_client

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/query")
    async def query(
        request: QueryRequest,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> StreamingResponse:
        require_scope(tenant, "rag:read")
        try:
            result = await service.query(
                request.query, tenant=tenant, top_k=request.top_k, filters=request.filters
            )
        except NotImplementedError as exc:
            raise HTTPException(status_code=501, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProviderRateLimited as exc:
            raise HTTPException(status_code=429, detail="An upstream model provider is rate limited",
                                headers={"Retry-After": "5"}) from exc
        except ProviderUnavailable as exc:
            raise HTTPException(status_code=503, detail="An upstream service is unavailable") from exc
        except ContentBlocked as exc:
            raise HTTPException(status_code=422, detail="The provider blocked this content") from exc
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail="An upstream provider request failed") from exc

        emit_audit_event(
            tenant_id=tenant.tenant_id, user_id=tenant.subject, tool_name="query",
            doc_ids=tuple(citation.doc_id for citation in result.citations), status="success",
        )

        async def stream() -> AsyncIterator[str]:
            yield _sse("status", {"status": "retrieved", "intent": result.intent.value})
            yield _sse("citations", [citation.model_dump(mode="json") for citation in result.citations])
            if result.answer:
                yield _sse("delta", {"text": result.answer})
            yield _sse("done", {"index_version": result.index_version})

        return StreamingResponse(
            stream(), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/internal/v1/mcp/pdf/search", response_model=McpSearchOutput)
    async def search_pdf_docs(
        request: PdfSearchRequest,
        tenant: TenantContext = Depends(internal_tenant),
    ) -> McpSearchOutput:
        require_scope(tenant, "rag:query")
        filters: dict[str, Any] = {"source_type": {"$eq": "pdf"}}
        if request.doc_ids is not None:
            filters["doc_id"] = {"$in": list(request.doc_ids)}
        if request.section is not None:
            filters["section"] = {"$eq": request.section}
        try:
            items = await service.retrieve_items(
                request.query, tenant=tenant, top_k=min(50, request.top_k + 1),
                metadata_filters=filters,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="The search request is invalid") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="The operation is not permitted") from exc
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Search is unavailable") from exc
        bounded_items, truncated = _bounded_search_items(items, request.top_k)
        return McpSearchOutput(
            index_version=service.active_index, items=bounded_items, truncated=truncated,
        )

    @app.post("/internal/v1/mcp/csv/semantic-query", response_model=McpSearchOutput)
    async def query_csv_semantic(
        request: CsvSemanticQueryRequest,
        tenant: TenantContext = Depends(internal_tenant),
    ) -> McpSearchOutput:
        require_scope(tenant, "rag:query")
        filters: dict[str, Any] = {"source_type": {"$eq": "csv"}}
        if request.dataset_id is not None:
            filters["dataset_id"] = {"$eq": request.dataset_id}
        for key, value in request.filters.items():
            if key in {"tenant_id", "index_version", "owner_id", "allowed_users", "allowed_groups"}:
                raise HTTPException(status_code=422, detail="A protected metadata filter was supplied")
            filters[key] = {"$eq": value}
        try:
            items = await service.retrieve_items(
                request.query, tenant=tenant, top_k=min(50, request.top_k + 1),
                metadata_filters=filters,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="The semantic query is invalid") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="The operation is not permitted") from exc
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=503, detail="CSV semantic search is unavailable") from exc
        bounded_items, truncated = _bounded_search_items(items, request.top_k)
        return McpSearchOutput(
            index_version=service.active_index, items=bounded_items, truncated=truncated,
        )

    @app.post("/internal/v1/mcp/csv/sql-query", response_model=CsvSqlQueryResponse)
    async def query_csv_sql(
        request: CsvSqlQueryRequest,
        tenant: TenantContext = Depends(internal_tenant),
    ) -> CsvSqlQueryResponse:
        require_scope(tenant, "rag:query")
        try:
            answer, citations, truncated = await service.run_analytics(
                request.intent_or_sql, tenant=tenant, dataset_id=request.dataset_id
            )
            answer_truncated = len(answer) > 50_000
            citations_truncated = len(citations) > 200
            return CsvSqlQueryResponse(
                result_text=answer[:50_000],
                citations=tuple(citations[:200]),
                truncated=truncated or answer_truncated or citations_truncated,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="The SQL query is invalid") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="The operation is not permitted") from exc
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=503, detail="CSV SQL query is unavailable") from exc

    @app.get("/internal/v1/mcp/sources", response_model=AccessibleSourcesResponse)
    async def list_accessible_sources(
        source_type: Literal["pdf", "csv"] | None = Query(default=None),
        tenant: TenantContext = Depends(internal_tenant),
        client: DocServiceClient = Depends(require_doc_client),
    ) -> AccessibleSourcesResponse:
        require_scope(tenant, "rag:read")
        try:
            return await client.list_sources(tenant=tenant, source_type=source_type)
        except (DocServiceUnavailable, ValueError) as exc:
            raise HTTPException(status_code=503, detail="Document sources are unavailable") from exc

    @app.get("/internal/v1/mcp/documents/{doc_id}/metadata", response_model=DocumentMetadataResponse)
    async def get_document_metadata(
        doc_id: str,
        tenant: TenantContext = Depends(internal_tenant),
        client: DocServiceClient = Depends(require_doc_client),
    ) -> DocumentMetadataResponse:
        require_scope(tenant, "rag:read")
        try:
            return await client.document_metadata(tenant=tenant, doc_id=doc_id)
        except DocServiceUnavailable as exc:
            status = 404 if exc.status_code == 404 else 503
            raise HTTPException(status_code=status, detail="Document metadata is unavailable") from exc

    @app.get("/internal/v1/mcp/documents/{doc_id}/pages/{page_number}", response_model=DocumentPageResponse)
    async def get_document_page(
        doc_id: str,
        page_number: int,
        tenant: TenantContext = Depends(internal_tenant),
        client: DocServiceClient = Depends(require_doc_client),
    ) -> DocumentPageResponse:
        require_scope(tenant, "rag:read")
        try:
            return await client.document_page(tenant=tenant, doc_id=doc_id, page_number=page_number)
        except DocServiceUnavailable as exc:
            status = 404 if "404" in str(exc) else 503
            raise HTTPException(status_code=status, detail="Document page content is unavailable") from exc

    @app.get("/internal/v1/mcp/csv-datasets/{dataset_id}/schema", response_model=CsvSchemaResponse)
    async def get_csv_schema(
        dataset_id: str,
        tenant: TenantContext = Depends(internal_tenant),
        client: DocServiceClient = Depends(require_doc_client),
    ) -> CsvSchemaResponse:
        require_scope(tenant, "rag:read")
        try:
            return await client.csv_schema(tenant=tenant, dataset_id=dataset_id)
        except DocServiceUnavailable as exc:
            status = 404 if "404" in str(exc) else 503
            raise HTTPException(status_code=status, detail="CSV schema is unavailable") from exc

    app.add_middleware(RequestContextMiddleware)
    return app
