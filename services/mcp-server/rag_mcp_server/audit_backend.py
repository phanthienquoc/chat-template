"""Audit decorator for MCP backend calls without recording tool arguments."""

from __future__ import annotations

import inspect
import logging
from functools import wraps
from typing import Any

from rag_contracts.auth import TenantContext
from rag_core.observability import current_request_context, emit_audit_event
from rag_mcp_server.capabilities import McpBackend

logger = logging.getLogger("rag.telemetry")


class AuditedMcpBackend:
    """Wrap each backend operation with actor/action/target/status audit emission."""

    def __init__(self, backend: McpBackend) -> None:
        self._backend = backend

    def __getattr__(self, name: str) -> Any:
        operation = getattr(self._backend, name)
        if not inspect.iscoroutinefunction(operation):
            return operation

        @wraps(operation)
        async def audited(*args: Any, **kwargs: Any) -> Any:
            tenant = kwargs.get("tenant")
            target_ids = self._target_ids(name, args, kwargs)
            try:
                result = await operation(*args, **kwargs)
            except Exception:
                self._emit(
                    name,
                    tenant=tenant,
                    target_ids=target_ids,
                    status="error",
                )
                raise
            self._emit(
                name,
                tenant=tenant,
                target_ids=target_ids,
                status="success",
            )
            return result

        return audited

    @staticmethod
    def _target_ids(
        name: str,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> tuple[str, ...]:
        if name == "search_pdf_docs":
            values = kwargs.get("doc_ids") or ()
            return tuple(sorted({value for value in values if isinstance(value, str) and value}))
        if name in {"query_csv_semantic", "query_csv_sql", "get_csv_schema"}:
            value = kwargs.get("dataset_id")
            if value is None and args and name != "query_csv_semantic":
                value = args[0]
            return (value,) if isinstance(value, str) and value else ()
        if name in {"get_document_metadata", "get_document_page"}:
            value = kwargs.get("doc_id")
            if value is None and args:
                value = args[0]
            return (value,) if isinstance(value, str) and value else ()
        return ()

    @staticmethod
    def _emit(
        action: str,
        *,
        tenant: Any,
        target_ids: tuple[str, ...],
        status: str,
    ) -> None:
        if not isinstance(tenant, TenantContext) or current_request_context() is None:
            return
        try:
            emit_audit_event(
                tenant_id=tenant.tenant_id,
                user_id=tenant.subject,
                tool_name=f"mcp.{action}",
                target_ids=target_ids,
                status=status,
            )
        except Exception:
            logger.exception("MCP audit event could not be emitted")
