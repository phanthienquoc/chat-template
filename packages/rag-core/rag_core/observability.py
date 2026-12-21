"""Request/trace context and privacy-conscious audit events for RAG services."""
from __future__ import annotations

import contextvars
import json
import logging
import re
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

_TRACEPARENT_RE = re.compile(
    r"^(?P<version>[0-9a-f]{2})-(?P<trace_id>[0-9a-f]{32})-"
    r"(?P<parent_id>[0-9a-f]{16})-(?P<flags>[0-9a-f]{2})$"
)
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
logger = logging.getLogger("rag.audit")


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: str
    trace_id: str
    traceparent: str


_request_context: contextvars.ContextVar[RequestContext | None] = (
    contextvars.ContextVar("rag_request_context", default=None)
)


def current_request_context() -> RequestContext | None:
    return _request_context.get()


def propagation_headers() -> dict[str, str]:
    """Headers for downstream HTTP calls made in the current request."""
    context = current_request_context()
    if context is None:
        return {}
    return {"x-request-id": context.request_id, "traceparent": context.traceparent}


async def inject_trace_headers(request: httpx.Request) -> None:
    """HTTPX request hook for forwarding context to internal downstream services."""
    for key, value in propagation_headers().items():
        request.headers.setdefault(key, value)


def _new_traceparent() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


def parse_traceparent(value: str | None) -> str | None:
    if value is None:
        return None
    match = _TRACEPARENT_RE.fullmatch(value.strip().lower())
    if match is None or match.group("version") == "ff":
        return None
    if int(match.group("trace_id"), 16) == 0 or int(match.group("parent_id"), 16) == 0:
        return None
    return value.strip().lower()


def _request_id(value: str | None) -> str:
    candidate = value.strip() if value else ""
    return candidate if _REQUEST_ID_RE.fullmatch(candidate) else secrets.token_hex(16)


class RequestContextMiddleware:
    """ASGI middleware that establishes and returns request/trace identifiers."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        request_id = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        incoming_traceparent = headers.get(b"traceparent", b"").decode(
            "ascii", errors="ignore"
        )
        traceparent = parse_traceparent(incoming_traceparent) or _new_traceparent()
        context = RequestContext(
            request_id=_request_id(request_id),
            trace_id=traceparent.split("-")[1],
            traceparent=traceparent,
        )
        token = _request_context.set(context)

        async def send_with_context(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_headers.extend(
                    [
                        (b"x-request-id", context.request_id.encode("ascii")),
                        (b"traceparent", context.traceparent.encode("ascii")),
                    ]
                )
                message = {**message, "headers": response_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_context)
        finally:
            _request_context.reset(token)


@dataclass(frozen=True, slots=True)
class AuditEvent:
    tenant_id: str
    user_id: str
    tool_name: str
    doc_ids: tuple[str, ...]
    status: str
    request_id: str
    trace_id: str
    sql_fingerprint: str | None = None
    occurred_at: str = ""

    def __post_init__(self) -> None:
        required = {
            "tenant_id": self.tenant_id,
            "user_id": self.user_id,
            "tool_name": self.tool_name,
            "status": self.status,
            "request_id": self.request_id,
            "trace_id": self.trace_id,
        }
        if any(not value.strip() for value in required.values()):
            raise ValueError("audit identity and status fields must be non-empty")
        if any(not doc_id.strip() for doc_id in self.doc_ids):
            raise ValueError("doc_ids must not contain empty values")
        if self.sql_fingerprint is not None and not re.fullmatch(
            r"[A-Fa-f0-9]{16,128}", self.sql_fingerprint
        ):
            raise ValueError("sql_fingerprint must be a hexadecimal digest")
        if not self.occurred_at:
            object.__setattr__(self, "occurred_at", datetime.now(UTC).isoformat())


def emit_audit_event(
    *,
    tenant_id: str,
    user_id: str,
    tool_name: str,
    doc_ids: tuple[str, ...] = (),
    status: str,
    sql_fingerprint: str | None = None,
) -> AuditEvent:
    """Emit structured audit data; raw SQL, prompts and access tokens are excluded."""
    context = current_request_context()
    if context is None:
        raise RuntimeError("audit events require an active request context")
    event = AuditEvent(
        tenant_id=tenant_id,
        user_id=user_id,
        tool_name=tool_name,
        doc_ids=doc_ids,
        status=status,
        request_id=context.request_id,
        trace_id=context.trace_id,
        sql_fingerprint=sql_fingerprint,
    )
    logger.info("rag.audit", extra={"audit": json.dumps(asdict(event), sort_keys=True)})
    return event
