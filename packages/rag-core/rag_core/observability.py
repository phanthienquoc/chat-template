"""OpenTelemetry tracing, W3C request context and privacy-conscious audit events."""

from __future__ import annotations

import atexit
import contextvars
import hashlib
import json
import logging
import os
import re
import secrets
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.propagate import extract, inject, set_global_textmap
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanKind, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

from rag_contracts.auth import TenantContext

_TRACEPARENT_RE = re.compile(
    r"^(?P<version>[0-9a-f]{2})-(?P<trace_id>[0-9a-f]{32})-"
    r"(?P<parent_id>[0-9a-f]{16})-(?P<flags>[0-9a-f]{2})$"
)
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
logger = logging.getLogger("rag.audit")
_telemetry_logger = logging.getLogger("rag.telemetry")
_request_context: contextvars.ContextVar[RequestContext | None] = (
    contextvars.ContextVar("rag_request_context", default=None)
)
_provider: TracerProvider | None = None
_httpx_instrumented = False
_telemetry_lock = threading.Lock()


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: str
    trace_id: str
    traceparent: str


def current_request_context() -> RequestContext | None:
    return _request_context.get()


def _resource_attributes(
    service_name: str,
    service_version: str,
    environment: str,
) -> dict[str, str]:
    if not service_name.strip() or not service_version.strip() or not environment.strip():
        raise ValueError("OpenTelemetry service name, version and environment are required")
    return {
        "service.name": service_name.strip(),
        "service.version": service_version.strip(),
        "deployment.environment": environment.strip(),
        "deployment.environment.name": environment.strip(),
    }


def _otlp_headers(value: str | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    if not value:
        return headers
    for item in value.split(","):
        key, separator, raw_value = item.partition("=")
        if separator and key.strip():
            headers[key.strip()] = raw_value.strip()
    return headers


def _httpx_request_hook(span: Any, request: tuple[Any, ...]) -> None:
    """Keep outbound spans useful without recording query strings or request bodies."""
    if not span.is_recording():
        return
    try:
        method, raw_url = request[0], request[1]
        method_text = method.decode("ascii", errors="replace") if isinstance(method, bytes) else str(method)
        if isinstance(raw_url, tuple) and len(raw_url) == 4:
            scheme, host, port, target = raw_url
            scheme_text = scheme.decode("ascii", errors="replace")
            host_text = host.decode("ascii", errors="replace")
            target_text = target.decode("ascii", errors="replace").split("?", 1)[0].split("#", 1)[0]
            authority = host_text + (f":{port}" if port is not None else "")
            safe_path = target_text
            safe_url = f"{scheme_text}://{authority}{target_text}"
        else:
            parsed = urlsplit(str(raw_url))
            authority = parsed.netloc.rsplit("@", 1)[-1]
            safe_path = parsed.path
            safe_url = urlunsplit((parsed.scheme, authority, parsed.path, "", ""))
        span.set_attribute("url.full", safe_url)
        span.set_attribute("http.url", safe_url)
        span.set_attribute("url.query", "")
        span.set_attribute("url.fragment", "")
        span.set_attribute("http.target", safe_path)
        span.update_name(f"HTTP {method_text.upper()}")
    except (IndexError, TypeError, ValueError):
        pass
    context = current_request_context()
    if context is not None:
        span.set_attribute("rag.request.id", context.request_id)


def configure_telemetry(
    *,
    service_name: str,
    service_version: str | None = None,
    environment: str | None = None,
) -> TracerProvider:
    """Configure one SDK provider and HTTPX propagation per service process."""
    global _provider, _httpx_instrumented
    with _telemetry_lock:
        if _provider is not None:
            return _provider

        version = service_version or os.getenv("OTEL_SERVICE_VERSION", "0.1.0")
        deployment = environment or os.getenv("DEPLOYMENT_ENVIRONMENT", os.getenv("APP_ENV", "local"))
        effective_name = os.getenv("OTEL_SERVICE_NAME", "").strip() or service_name
        resource = Resource.create(
            _resource_attributes(effective_name, version, deployment)
        )
        provider = TracerProvider(resource=resource)

        traces_endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip()
        base_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
        if not traces_endpoint and base_endpoint:
            traces_endpoint = base_endpoint.rstrip("/") + "/v1/traces"
        if traces_endpoint:
            if not traces_endpoint.startswith(("http://", "https://")):
                raise ValueError("OTEL exporter endpoint must use HTTP or HTTPS")
            exporter = OTLPSpanExporter(
                endpoint=traces_endpoint,
                headers=_otlp_headers(os.getenv("OTEL_EXPORTER_OTLP_HEADERS")),
            )
            provider.add_span_processor(BatchSpanProcessor(exporter))
        else:
            _telemetry_logger.warning(
                "OTEL exporter endpoint is unset; spans are recorded but not exported"
            )

        trace.set_tracer_provider(provider)
        set_global_textmap(TraceContextTextMapPropagator())
        sanitize_key = "OTEL_INSTRUMENTATION_HTTP_CAPTURE_HEADERS_SANITIZE_FIELDS"
        sensitive_headers = {
            "authorization", "cookie", "set-cookie", "proxy-authorization",
            "x-api-key", ".*token.*", ".*secret.*", ".*key.*"
        }
        configured_sensitive = {
            value.strip() for value in os.getenv(sanitize_key, "").split(",") if value.strip()
        }
        os.environ[sanitize_key] = ",".join(sorted(configured_sensitive | sensitive_headers))
        HTTPXClientInstrumentor().instrument(
            tracer_provider=provider,
            request_hook=_httpx_request_hook,
        )
        _provider = provider
        _httpx_instrumented = True
        atexit.register(shutdown_telemetry)
        return provider


def shutdown_telemetry() -> None:
    """Flush buffered spans during graceful process exit."""
    global _provider, _httpx_instrumented
    with _telemetry_lock:
        provider = _provider
        if provider is None:
            return
        try:
            provider.force_flush(timeout_millis=3000)
        finally:
            provider.shutdown()
            if _httpx_instrumented:
                HTTPXClientInstrumentor().uninstrument()
                _httpx_instrumented = False
            _provider = None


def propagation_headers() -> dict[str, str]:
    """Headers for downstream HTTP calls made in the current request."""
    context = current_request_context()
    if context is None:
        return {}
    return {"x-request-id": context.request_id, "traceparent": context.traceparent}


async def inject_trace_headers(request: httpx.Request) -> None:
    """HTTPX event hook for forwarding request ID and current server span context."""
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


def _service_name(app: Any) -> str:
    title = str(getattr(app, "title", "") or "").casefold()
    if "document" in title:
        return "rag-doc-service"
    if "query" in title:
        return "rag-query-api"
    if "mcp" in title:
        return "rag-mcp-server"
    return os.getenv("OTEL_SERVICE_NAME", "rag-service")


def _document_mutation(
    method: str, path: str, *, status_code: int
) -> tuple[str, tuple[str, ...]] | None:
    parts = [part for part in path.split("/") if part]
    if method == "POST" and path == "/v1/query" and status_code >= 400:
        return "query.execute", ()
    if method == "POST" and parts == ["v1", "documents", "uploads"]:
        return "document.upload.create", ()
    if len(parts) == 4 and parts[:2] == ["v1", "documents"]:
        document_id = parts[2]
        if not document_id:
            return None
        if method == "POST" and parts[3] == "complete":
            return "document.upload.complete", (document_id,)
        if method == "PUT" and parts[3] == "acl":
            return "document.acl.update", (document_id,)
    return None


def _emit_document_audit(
    scope: dict[str, Any],
    *,
    status_code: int,
    target_ids_override: tuple[str, ...] | None = None,
) -> None:
    state = scope.get("state")
    tenant = state.get("tenant_context") if isinstance(state, dict) else None
    if not isinstance(tenant, TenantContext):
        return
    spec = _document_mutation(
        str(scope.get("method", "")).upper(),
        str(scope.get("path", "")),
        status_code=status_code,
    )
    if spec is None:
        return
    action, target_ids = spec
    if target_ids_override is not None:
        target_ids = target_ids_override
    try:
        emit_audit_event(
            tenant_id=tenant.tenant_id,
            user_id=tenant.subject,
            tool_name=action,
            target_ids=target_ids,
            status="success" if status_code < 400 else "error",
            status_code=status_code,
        )
    except Exception:
        _telemetry_logger.exception("document audit event could not be emitted")


class RequestContextMiddleware:
    """ASGI server-span middleware with validated W3C parent and safe audit hooks."""

    def __init__(self, app: Any, *, tracer: Any | None = None) -> None:
        self.app = app
        self.tracer = tracer
        self._telemetry_configured = tracer is not None

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        if not self._telemetry_configured:
            configure_telemetry(service_name=_service_name(scope.get("app", self.app)))
            self.tracer = trace.get_tracer("rag-core.observability")
            self._telemetry_configured = True
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        request_id = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        incoming_traceparent = headers.get(b"traceparent", b"").decode(
            "ascii", errors="ignore"
        )
        validated_parent = parse_traceparent(incoming_traceparent)
        parent_context = (
            extract({"traceparent": validated_parent})
            if validated_parent is not None
            else Context()
        )
        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", "/"))
        attributes = {
            "http.request.method": method,
            "url.path": path,
            "rag.request.id": _request_id(request_id),
        }
        if scope.get("scheme"):
            attributes["url.scheme"] = str(scope["scheme"])
        server = scope.get("server")
        if isinstance(server, (tuple, list)) and server:
            attributes["server.address"] = str(server[0])

        status_code = 500
        response_body = bytearray()
        upload_create = method == "POST" and path == "/v1/documents/uploads"
        upload_body_overflow = False
        context_token: contextvars.Token[RequestContext | None] | None = None
        if self.tracer is None:
            raise RuntimeError("OpenTelemetry tracer is not configured")
        with self.tracer.start_as_current_span(
            f"HTTP {method}",
            context=parent_context,
            kind=SpanKind.SERVER,
            attributes=attributes,
        ) as span:
            span_context = span.get_span_context()
            trace_id = f"{span_context.trace_id:032x}"
            span_id = f"{span_context.span_id:016x}"
            flags = f"{int(span_context.trace_flags):02x}"
            carrier: dict[str, str] = {}
            inject(carrier)
            outgoing_traceparent = carrier.get(
                "traceparent",
                f"00-{trace_id}-{span_id}-{flags}",
            )
            context = RequestContext(
                request_id=str(attributes["rag.request.id"]),
                trace_id=trace_id,
                traceparent=outgoing_traceparent,
            )
            context_token = _request_context.set(context)

            async def send_with_context(message: dict[str, Any]) -> None:
                nonlocal status_code, upload_body_overflow
                if message.get("type") == "http.response.body" and upload_create and status_code < 400:
                    chunk = message.get("body", b"")
                    if isinstance(chunk, bytes) and len(response_body) + len(chunk) <= 65_536:
                        response_body.extend(chunk)
                    else:
                        upload_body_overflow = True
                        response_body.clear()
                if message.get("type") == "http.response.start":
                    status_code = int(message.get("status", 500))
                    span.set_attribute("http.response.status_code", status_code)
                    route = scope.get("route")
                    route_path = getattr(route, "path", None)
                    if isinstance(route_path, str):
                        span.set_attribute("http.route", route_path)
                    if status_code >= 500:
                        span.set_status(Status(StatusCode.ERROR))
                    response_headers = [
                        (key, value)
                        for key, value in message.get("headers", [])
                        if key.lower() not in {b"x-request-id", b"traceparent"}
                    ]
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
            except Exception as exc:
                span.set_attribute("error.type", type(exc).__name__)
                span.set_status(Status(StatusCode.ERROR))
                raise
            finally:
                upload_target_ids: tuple[str, ...] | None = None
                if upload_create and status_code < 400 and response_body and not upload_body_overflow:
                    try:
                        payload = json.loads(response_body.decode("utf-8"))
                        document_id = payload.get("document_id") if isinstance(payload, dict) else None
                        if isinstance(document_id, str) and document_id:
                            upload_target_ids = (document_id,)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        upload_target_ids = ()
                    finally:
                        response_body.clear()
                _emit_document_audit(
                    scope, status_code=status_code, target_ids_override=upload_target_ids
                )
                if context_token is not None:
                    _request_context.reset(context_token)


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
    target_ids: tuple[str, ...] = ()
    status_code: int | None = None
    action: str = ""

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
        if not self.action:
            object.__setattr__(self, "action", self.tool_name)
        elif not self.action.strip():
            raise ValueError("audit action must not be empty")
        if any(not value.strip() for value in (*self.doc_ids, *self.target_ids)):
            raise ValueError("audit target IDs must not contain empty values")
        if self.status_code is not None and not 100 <= self.status_code <= 599:
            raise ValueError("status_code must be a valid HTTP status")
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
    target_ids: tuple[str, ...] = (),
    status: str,
    status_code: int | None = None,
    sql_fingerprint: str | None = None,
) -> AuditEvent:
    """Emit actor/action/target metadata only; never raw SQL, prompts or content."""
    context = current_request_context()
    if context is None:
        raise RuntimeError("audit events require an active request context")
    event = AuditEvent(
        tenant_id=tenant_id,
        user_id=user_id,
        tool_name=tool_name,
        doc_ids=doc_ids,
        target_ids=target_ids,
        status=status,
        status_code=status_code,
        action=tool_name,
        request_id=context.request_id,
        trace_id=context.trace_id,
        sql_fingerprint=sql_fingerprint,
    )
    logger.info("rag.audit", extra={"audit": json.dumps(asdict(event), sort_keys=True)})
    return event


def sql_fingerprint(statement: str) -> str:
    """Return a one-way SHA-256 digest without retaining SQL text."""
    if not statement.strip():
        raise ValueError("statement must not be empty")
    return hashlib.sha256(statement.encode("utf-8")).hexdigest()
