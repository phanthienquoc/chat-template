import pytest

from rag_clients.sql_store.postgres import PostgresSqlStore


def test_postgres_sql_store_requires_database_url():
    with pytest.raises(ValueError, match="database_url"):
        PostgresSqlStore(database_url="")


@pytest.mark.parametrize("timeout", [0, 99, 30001])
def test_postgres_sql_store_rejects_unsafe_timeout(timeout):
    with pytest.raises(ValueError, match="statement_timeout"):
        PostgresSqlStore(database_url="postgresql://localhost/rag", statement_timeout_ms=timeout)


@pytest.mark.parametrize("role", ["rag-readonly", "rag readonly", "RAG_READONLY"])
def test_postgres_sql_store_rejects_unsafe_role_name(role):
    with pytest.raises(ValueError, match="readonly_role"):
        PostgresSqlStore(database_url="postgresql://localhost/rag", readonly_role=role)


def test_sql_audit_records_only_fingerprint_and_dataset_targets(monkeypatch):
    import hashlib

    from rag_contracts.auth import TenantContext

    captured = {}
    monkeypatch.setattr(
        "rag_clients.sql_store.postgres.current_request_context",
        lambda: object(),
    )
    monkeypatch.setattr(
        "rag_clients.sql_store.postgres.emit_audit_event",
        lambda **kwargs: captured.update(kwargs),
    )
    statement = "SELECT secret_value FROM tenant_sales"
    tenant = TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://query.example",
    )

    PostgresSqlStore._emit_sql_audit(
        statement=statement,
        tenant=tenant,
        allowed_datasets=frozenset({"dataset-b", "dataset-a"}),
        status="success",
    )

    assert captured["tool_name"] == "sql.execute"
    assert captured["target_ids"] == ("dataset-a", "dataset-b")
    assert captured["sql_fingerprint"] == hashlib.sha256(statement.encode()).hexdigest()
    assert statement not in repr(captured)


def test_sql_audit_is_skipped_without_request_context(monkeypatch):
    captured = []
    monkeypatch.setattr(
        "rag_clients.sql_store.postgres.current_request_context",
        lambda: None,
    )
    monkeypatch.setattr(
        "rag_clients.sql_store.postgres.emit_audit_event",
        lambda **kwargs: captured.append(kwargs),
    )
    tenant = __import__("rag_contracts.auth", fromlist=["TenantContext"]).TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id="tenant-1",
        audience="https://query.example",
    )

    PostgresSqlStore._emit_sql_audit(
        statement="SELECT 1",
        tenant=tenant,
        allowed_datasets=frozenset({"dataset-a"}),
        status="error",
    )

    assert captured == []
