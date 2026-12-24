"""SSE endpoint for grounded RAG queries."""

from __future__ import annotations

import json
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


def _sse(event: str, payload: Any) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {data}\n\n"


def create_app(
    service: RagQueryService,
    tenant_provider: Callable[..., TenantContext],
    *,
    internal_tenant_provider: Callable[..., TenantContext] | None = None,
) -> FastAPI:
    app = FastAPI(title="RAG Query API", version="1.0.0")
    # Internal MCP routes bind this dependency explicitly; the public SSE
    # endpoint retains its existing inbound-user issuer verifier.
    app.state.internal_tenant_provider = internal_tenant_provider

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
                request.query,
                tenant=tenant,
                top_k=request.top_k,
                filters=request.filters,
            )
        except NotImplementedError as exc:
            raise HTTPException(status_code=501, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ProviderRateLimited as exc:
            raise HTTPException(
                status_code=429,
                detail="An upstream model provider is rate limited",
                headers={"Retry-After": "5"},
            ) from exc
        except ProviderUnavailable as exc:
            raise HTTPException(status_code=503, detail="An upstream service is unavailable") from exc
        except ContentBlocked as exc:
            raise HTTPException(status_code=422, detail="The provider blocked this content") from exc
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail="An upstream provider request failed") from exc

        emit_audit_event(
            tenant_id=tenant.tenant_id,
            user_id=tenant.subject,
            tool_name="query",
            doc_ids=tuple(citation.doc_id for citation in result.citations),
            status="success",
        )

        async def stream() -> AsyncIterator[str]:
            yield _sse("status", {"status": "retrieved", "intent": result.intent.value})
            yield _sse(
                "citations",
                [citation.model_dump(mode="json") for citation in result.citations],
            )
            if result.answer:
                yield _sse("delta", {"text": result.answer})
            yield _sse("done", {"index_version": result.index_version})

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    app.add_middleware(RequestContextMiddleware)
    return app
