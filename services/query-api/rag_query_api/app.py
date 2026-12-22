"""SSE endpoint for grounded RAG queries."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any, AsyncIterator

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from rag_contracts.auth import TenantContext
from rag_contracts.models import QueryRequest
from rag_contracts.ports.errors import (
    ContentBlocked,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
)
from rag_core.auth.fastapi import require_scope
from rag_core.observability import RequestContextMiddleware, emit_audit_event
from rag_query_api.service import RagQueryService

logger = logging.getLogger(__name__)


def _sse(event: str, payload: Any) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\\ndata: {data}\\n\\n"


def create_app(
    service: RagQueryService,
    tenant_provider: Callable[..., TenantContext],
) -> FastAPI:
    app = FastAPI(title="RAG Query API", version="1.0.0")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/query")
    async def query(
        request: QueryRequest,
        tenant: TenantContext = Depends(tenant_provider),
    ) -> StreamingResponse:
        require_scope(tenant, "rag:read")

        async def stream() -> AsyncIterator[str]:
            completed = False
            citations: tuple[Any, ...] = ()
            try:
                async for event, payload in service.stream_query(
                    request.query,
                    tenant=tenant,
                    top_k=request.top_k,
                    filters=request.filters,
                ):
                    if event == "citations":
                        citations = tuple(payload)
                    if event == "done":
                        completed = True
                    yield _sse(event, payload)
                if completed:
                    try:
                        emit_audit_event(
                            tenant_id=tenant.tenant_id,
                            user_id=tenant.subject,
                            tool_name="query",
                            doc_ids=tuple(
                                str(item.get("doc_id"))
                                for item in citations
                                if isinstance(item, dict) and item.get("doc_id")
                            ),
                            status="success",
                        )
                    except Exception as exc:
                        logger.error("Query audit emission failed (%s)", type(exc).__name__)
            except HTTPException as exc:
                # Once StreamingResponse starts, the HTTP status is already
                # committed. Preserve a typed SSE error instead of collapsing
                # quota/authorization rejections into the generic query_failed.
                is_quota = exc.status_code == 429
                payload: dict[str, Any] = {
                    "code": "quota_exceeded" if is_quota else "request_rejected",
                    "message": (
                        "The tenant request quota has been exceeded"
                        if is_quota
                        else "The query request was rejected"
                    ),
                }
                retry_after = (exc.headers or {}).get("Retry-After")
                if is_quota and retry_after and retry_after.isdigit():
                    payload["retry_after"] = int(retry_after)
                yield _sse("error", payload)
            except ProviderRateLimited:
                yield _sse("error", {
                    "code": "provider_rate_limited",
                    "message": "An upstream model provider is rate limited",
                    "retry_after": 5,
                })
            except ProviderUnavailable:
                yield _sse("error", {
                    "code": "provider_unavailable",
                    "message": "An upstream service is unavailable",
                })
            except ContentBlocked:
                yield _sse("error", {
                    "code": "content_blocked",
                    "message": "The provider blocked this content",
                })
            except ProviderError:
                yield _sse("error", {
                    "code": "provider_error",
                    "message": "An upstream provider request failed",
                })
            except PermissionError:
                yield _sse("error", {
                    "code": "access_denied",
                    "message": "The request is not authorized",
                })
            except Exception:
                yield _sse("error", {
                    "code": "query_failed",
                    "message": "The query could not be completed",
                })

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    app.add_middleware(RequestContextMiddleware)
    return app
