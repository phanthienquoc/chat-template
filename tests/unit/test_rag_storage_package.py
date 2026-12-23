from rag_storage import PostgresDocumentRepository


def test_repository_factory_is_tenant_neutral_and_keeps_dsn():
    repository = PostgresDocumentRepository.from_dsn(
        "postgresql://rag:secret@localhost:5432/rag"
    )

    assert repository.database_url == "postgresql://rag:secret@localhost:5432/rag"


def test_repository_tenant_connection_sets_isolation_before_tenant_context(monkeypatch):
    import asyncio

    from rag_storage.postgres_repository import PostgresDocumentRepository

    calls = []

    class FakeTransaction:
        async def __aenter__(self):
            calls.append("BEGIN")

        async def __aexit__(self, *args):
            calls.append("END")

    class FakeConnection:
        def transaction(self):
            return FakeTransaction()

        async def execute(self, statement, params=None):
            calls.append(statement)

        async def close(self):
            calls.append("CLOSE")

    async def connect(*args, **kwargs):
        return FakeConnection()

    monkeypatch.setattr(
        "rag_storage.postgres_repository.AsyncConnection.connect", connect
    )
    repository = PostgresDocumentRepository(database_url="postgresql://unused")
    connection, transaction = asyncio.run(
        repository._tenant_connection("tenant-a", repeatable_read=True)
    )
    assert calls[:3] == [
        "BEGIN",
        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ",
        "SELECT set_config('app.tenant_id', %s, true)",
    ]
    asyncio.run(repository._close(connection, transaction))


def test_csv_deletion_identifier_matches_canonical_ingest_loader():
    from rag_storage.postgres_repository import _csv_dataset_names
    from rag_ingest_worker.csv_dataset import _dataset_names

    tenant_id, dataset_id = "tenant-a", "dataset-a"
    table_name, view_name = _csv_dataset_names(tenant_id, dataset_id)
    loader_table, loader_view, _ = _dataset_names(tenant_id, dataset_id)
    assert (table_name, view_name) == (loader_table, loader_view)
