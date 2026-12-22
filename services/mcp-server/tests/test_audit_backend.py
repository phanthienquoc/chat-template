import json

import pytest

from rag_contracts.auth import TenantContext
from rag_core.observability import RequestContextMiddleware
from rag_mcp_server.audit_backend import AuditedMcpBackend


def tenant():
    return TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://mcp.example",
        scopes=frozenset({"rag:read"}),
    )


@pytest.mark.asyncio
async def test_mcp_backend_audit_records_action_actor_target_and_success(caplog):
    class Backend:
        async def get_document_metadata(self, doc_id, *, tenant):
            return {"doc_id": doc_id}

    backend = AuditedMcpBackend(Backend())
    result = {}

    async def app(scope, receive, send):
        result["value"] = await backend.get_document_metadata(
            "doc-1", tenant=tenant()
        )

    async def send(message):
        return None

    with caplog.at_level("INFO", logger="rag.audit"):
        await RequestContextMiddleware(app)(
            {"type": "http", "method": "POST", "path": "/mcp", "headers": []},
            lambda: None,
            send,
        )

    assert result["value"] == {"doc_id": "doc-1"}
    record = next(item for item in caplog.records if item.name == "rag.audit")
    payload = json.loads(record.audit)
    assert payload["tenant_id"] == "tenant-1"
    assert payload["user_id"] == "user-1"
    assert payload["action"] == "mcp.get_document_metadata"
    assert payload["target_ids"] == ["doc-1"]
    assert payload["status"] == "success"


@pytest.mark.asyncio
async def test_mcp_backend_audit_records_failure_without_arguments(caplog):
    class Backend:
        async def query_csv_sql(self, dataset_id, intent_or_sql, *, tenant):
            raise RuntimeError("query rejected")

    backend = AuditedMcpBackend(Backend())

    async def app(scope, receive, send):
        with pytest.raises(RuntimeError, match="query rejected"):
            await backend.query_csv_sql(
                "dataset-1", "SELECT private_column FROM private_table", tenant=tenant()
            )

    async def send(message):
        return None

    with caplog.at_level("INFO", logger="rag.audit"):
        await RequestContextMiddleware(app)(
            {"type": "http", "method": "POST", "path": "/mcp", "headers": []},
            lambda: None,
            send,
        )

    record = next(item for item in caplog.records if item.name == "rag.audit")
    payload = json.loads(record.audit)
    assert payload["action"] == "mcp.query_csv_sql"
    assert payload["target_ids"] == ["dataset-1"]
    assert payload["status"] == "error"
    assert "SELECT private_column" not in record.audit
