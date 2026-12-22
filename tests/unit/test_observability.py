import json

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from opentelemetry import trace

from rag_contracts.auth import TenantContext
from rag_core.auth.fastapi import tenant_dependency

from rag_core.observability import (
    AuditEvent,
    RequestContextMiddleware,
    current_request_context,
    emit_audit_event,
    inject_trace_headers,
    parse_traceparent,
)


VALID_TRACEPARENT = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


def test_traceparent_accepts_w3c_value_and_rejects_invalid_values():
    assert parse_traceparent(VALID_TRACEPARENT) == VALID_TRACEPARENT
    assert parse_traceparent("00-00000000000000000000000000000000-00f067aa0ba902b7-01") is None
    assert parse_traceparent("ff-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01") is None
    assert parse_traceparent("not-a-trace") is None


@pytest.mark.asyncio
async def test_middleware_propagates_request_and_trace_ids():
    observed = {}

    async def app(scope, receive, send):
        observed["context"] = current_request_context()
        observed["span_context"] = trace.get_current_span().get_span_context()
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent = []
    async def send(message):
        sent.append(message)

    middleware = RequestContextMiddleware(app)
    await middleware(
        {"type": "http", "headers": [
            (b"x-request-id", b"req-123"),
            (b"traceparent", VALID_TRACEPARENT.encode()),
        ]},
        lambda: None,
        send,
    )

    assert observed["context"].request_id == "req-123"
    assert observed["context"].trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    response_headers = dict(sent[0]["headers"])
    assert response_headers[b"x-request-id"] == b"req-123"
    response_traceparent = response_headers[b"traceparent"].decode()
    assert parse_traceparent(response_traceparent) == response_traceparent
    assert response_traceparent != VALID_TRACEPARENT
    assert response_traceparent.split("-")[1] == observed["context"].trace_id
    span_context = observed["span_context"]
    assert response_traceparent.split("-")[2] == f"{span_context.span_id:016x}"
    assert observed["span_context"].is_valid
    assert current_request_context() is None


@pytest.mark.asyncio
async def test_middleware_replaces_invalid_request_id_and_traceparent():
    observed = {}

    async def app(scope, receive, send):
        observed["context"] = current_request_context()
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def send(message):
        return None

    await RequestContextMiddleware(app)(
        {"type": "http", "headers": [
            (b"x-request-id", b"contains spaces"),
            (b"traceparent", b"invalid"),
        ]},
        lambda: None,
        send,
    )
    context = observed["context"]
    assert context is not None
    assert context.request_id != "contains spaces"
    assert len(context.trace_id) == 32


@pytest.mark.asyncio
async def test_audit_event_contains_required_fields_without_raw_sql(caplog):
    async def app(scope, receive, send):
        event = emit_audit_event(
            tenant_id="tenant-a",
            user_id="user-a",
            tool_name="search_documents",
            doc_ids=("doc-1", "doc-2"),
            status="success",
            sql_fingerprint="a" * 64,
        )
        assert event.trace_id == current_request_context().trace_id

    async def send(message):
        return None

    with caplog.at_level("INFO", logger="rag.audit"):
        await RequestContextMiddleware(app)(
            {"type": "http", "headers": []}, lambda: None, send
        )

    record = next(item for item in caplog.records if item.name == "rag.audit")
    payload = json.loads(record.audit)
    assert payload["tenant_id"] == "tenant-a"
    assert payload["doc_ids"] == ["doc-1", "doc-2"]
    assert payload["sql_fingerprint"] == "a" * 64
    assert "SELECT" not in record.audit


def test_audit_event_rejects_missing_identity_and_invalid_fingerprint():
    with pytest.raises(ValueError):
        AuditEvent(
            tenant_id="", user_id="u", tool_name="search", doc_ids=(),
            status="ok", request_id="r", trace_id="t",
        )
    with pytest.raises(ValueError):
        AuditEvent(
            tenant_id="t", user_id="u", tool_name="search", doc_ids=(),
            status="ok", request_id="r", trace_id="x", sql_fingerprint="SELECT *",
        )


@pytest.mark.asyncio
async def test_audit_requires_request_context():
    with pytest.raises(RuntimeError):
        emit_audit_event(
            tenant_id="t", user_id="u", tool_name="search", status="ok"
        )


@pytest.mark.asyncio
async def test_httpx_hook_propagates_context_headers():
    captured = {}

    async def app(scope, receive, send):
        request = __import__("httpx").Request("GET", "https://internal.example")
        await inject_trace_headers(request)
        captured.update(request.headers)

    async def send(message):
        return None

    await RequestContextMiddleware(app)(
        {"type": "http", "headers": [
            (b"x-request-id", b"req-forward"),
            (b"traceparent", VALID_TRACEPARENT.encode()),
        ]},
        lambda: None,
        send,
    )
    assert captured["x-request-id"] == "req-forward"
    assert parse_traceparent(captured["traceparent"]) == captured["traceparent"]
    assert captured["traceparent"] != VALID_TRACEPARENT


@pytest.mark.asyncio
async def test_httpx_hook_does_not_replace_explicit_trace_headers():
    from httpx import Request

    async def app(scope, receive, send):
        request = Request(
            "GET",
            "https://internal.example",
            headers={"x-request-id": "downstream-id", "traceparent": VALID_TRACEPARENT},
        )
        await inject_trace_headers(request)
        assert request.headers["x-request-id"] == "downstream-id"
        assert request.headers["traceparent"] == VALID_TRACEPARENT

    async def send(message):
        return None

    await RequestContextMiddleware(app)(
        {"type": "http", "headers": [(b"x-request-id", b"upstream-id")]},
        lambda: None,
        send,
    )


def test_resource_attributes_include_service_version_and_environment():
    from rag_core.observability import _resource_attributes

    attributes = _resource_attributes("rag-query-api", "0.1.0", "staging")
    assert attributes["service.name"] == "rag-query-api"
    assert attributes["service.version"] == "0.1.0"
    assert attributes["deployment.environment"] == "staging"


@pytest.mark.asyncio
async def test_document_acl_mutation_is_audited_with_target_and_http_status(caplog):
    tenant = TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://doc.example",
        scopes=frozenset({"rag:write"}),
    )

    async def app(scope, receive, send):
        scope.setdefault("state", {})["tenant_context"] = tenant
        await send({"type": "http.response.start", "status": 403, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def send(message):
        return None

    with caplog.at_level("INFO", logger="rag.audit"):
        await RequestContextMiddleware(app)(
            {
                "type": "http",
                "method": "PUT",
                "path": "/v1/documents/doc-7/acl",
                "headers": [],
            },
            lambda: None,
            send,
        )

    record = next(item for item in caplog.records if item.name == "rag.audit")
    payload = json.loads(record.audit)
    assert payload["action"] == "document.acl.update"
    assert payload["target_ids"] == ["doc-7"]
    assert payload["status"] == "error"
    assert payload["status_code"] == 403


def test_audit_event_supports_non_document_target_ids():
    event = AuditEvent(
        tenant_id="tenant-1",
        user_id="user-1",
        tool_name="sql.execute",
        doc_ids=(),
        target_ids=("dataset-1",),
        status="success",
        request_id="request-1",
        trace_id="a" * 32,
    )
    assert event.action == "sql.execute"
    assert event.target_ids == ("dataset-1",)


def test_httpx_request_hook_redacts_query_and_fragment():
    from httpx import URL

    from rag_core.observability import _httpx_request_hook

    class Span:
        def __init__(self):
            self.attributes = {}
            self.name = ""

        def is_recording(self):
            return True

        def set_attribute(self, key, value):
            self.attributes[key] = value

        def update_name(self, value):
            self.name = value

    span = Span()
    _httpx_request_hook(
        span,
        ("GET", URL("https://provider.example/v1/query?api_key=secret#fragment"), {}, None, {}),
    )

    assert span.attributes["url.full"] == "https://provider.example/v1/query"
    assert "secret" not in repr(span.attributes)
    assert span.name == "HTTP GET"

    tuple_span = Span()
    _httpx_request_hook(
        tuple_span,
        (b"GET", (b"https", b"provider.example", 443, b"/v1/query?token=secret"), {}, None, {}),
    )
    assert tuple_span.attributes["url.full"] == "https://provider.example:443/v1/query"
    assert "secret" not in repr(tuple_span.attributes)


def test_tenant_dependency_exposes_only_verified_context_to_scope():
    tenant = TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://doc.example",
        scopes=frozenset({"rag:read"}),
    )

    class Verifier:
        def verify(self, token):
            assert token == "valid-token"
            return tenant

    app = FastAPI()

    @app.get("/whoami")
    async def whoami(
        request: Request,
        verified: TenantContext = Depends(tenant_dependency(Verifier())),
    ):
        return {
            "tenant_id": verified.tenant_id,
            "state_tenant_id": request.state.tenant_context.tenant_id,
        }

    app.add_middleware(RequestContextMiddleware)
    response = TestClient(app).get(
        "/whoami", headers={"Authorization": "Bearer valid-token"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "tenant_id": "tenant-1",
        "state_tenant_id": "tenant-1",
    }


@pytest.mark.asyncio
async def test_document_upload_audit_extracts_only_created_document_id(caplog):
    tenant = TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://doc.example",
        scopes=frozenset({"rag:write"}),
    )
    response_body = json.dumps({
        "document_id": "doc-created",
        "upload_url": "https://storage.example/signed?secret=do-not-log",
    }).encode()

    async def app(scope, receive, send):
        scope.setdefault("state", {})["tenant_context"] = tenant
        await send({"type": "http.response.start", "status": 201, "headers": []})
        await send({"type": "http.response.body", "body": response_body, "more_body": False})

    async def send(message):
        return None

    with caplog.at_level("INFO", logger="rag.audit"):
        await RequestContextMiddleware(app)(
            {
                "type": "http",
                "method": "POST",
                "path": "/v1/documents/uploads",
                "headers": [],
            },
            lambda: None,
            send,
        )

    record = next(item for item in caplog.records if item.name == "rag.audit")
    payload = json.loads(record.audit)
    assert payload["action"] == "document.upload.create"
    assert payload["target_ids"] == ["doc-created"]
    assert payload["status_code"] == 201
    assert "signed?secret" not in record.audit


@pytest.mark.asyncio
async def test_authenticated_query_failure_is_audited(caplog):
    tenant = TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://query.example",
        scopes=frozenset({"rag:read"}),
    )

    async def app(scope, receive, send):
        scope.setdefault("state", {})["tenant_context"] = tenant
        await send({"type": "http.response.start", "status": 503, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def send(message):
        return None

    with caplog.at_level("INFO", logger="rag.audit"):
        await RequestContextMiddleware(app)(
            {
                "type": "http",
                "method": "POST",
                "path": "/v1/query",
                "headers": [],
            },
            lambda: None,
            send,
        )

    record = next(item for item in caplog.records if item.name == "rag.audit")
    payload = json.loads(record.audit)
    assert payload["action"] == "query.execute"
    assert payload["status"] == "error"
    assert payload["status_code"] == 503
