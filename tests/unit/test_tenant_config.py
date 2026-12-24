import pytest

from rag_query_api.tenant_config import PostgresTenantConfigStore


class FakeCursor:
    async def fetchone(self):
        return {"active_index": "tenant-index-9"}


class FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeConnection:
    def __init__(self):
        self.statements = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def transaction(self):
        return FakeTransaction()

    async def execute(self, statement, parameters=None):
        self.statements.append((statement, parameters))
        if statement.startswith("SELECT active_index"):
            return FakeCursor()
        return FakeCursor()


@pytest.mark.asyncio
async def test_postgres_tenant_config_reads_active_index_with_tenant_rls(monkeypatch):
    connection = FakeConnection()

    async def connect(*args, **kwargs):
        assert kwargs["row_factory"] is not None
        return connection

    monkeypatch.setattr(
        "rag_query_api.tenant_config.AsyncConnection.connect", connect
    )
    store = PostgresTenantConfigStore(database_url="postgresql://unused")
    result = await store.get_active_index("tenant-1")

    assert result == "tenant-index-9"
    assert connection.statements[0][0] == "SET TRANSACTION READ ONLY"
    assert "app.tenant_id" in connection.statements[1][0]
    assert connection.statements[1][1] == ("tenant-1",)
    assert connection.statements[2][0] == 'SET LOCAL ROLE "rag_readonly"'
    assert connection.statements[3][1] == ("tenant-1",)


def test_postgres_tenant_config_rejects_missing_or_unsafe_inputs():
    with pytest.raises(ValueError):
        PostgresTenantConfigStore(database_url="")
    with pytest.raises(ValueError):
        PostgresTenantConfigStore(database_url="postgresql://unused", readonly_role='rag"; DROP TABLE tenants;--')
