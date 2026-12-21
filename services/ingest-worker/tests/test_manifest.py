from unittest.mock import AsyncMock

import pytest

from rag_ingest_worker.manifest import PostgresChunkManifestWriter


def test_manifest_writer_requires_database_url():
    with pytest.raises(ValueError, match="database_url"):
        PostgresChunkManifestWriter(database_url="")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tenant_id", ""),
        ("doc_id", ""),
        ("doc_version_hash", ""),
        ("index_version", ""),
    ],
)
async def test_manifest_writer_rejects_missing_identity(field, value):
    writer = PostgresChunkManifestWriter(database_url="postgresql://unused")
    args = {
        "tenant_id": "tenant-a",
        "doc_id": "doc-a",
        "doc_version_hash": "hash-a",
        "index_version": "v1",
        "chunk_ids": ("chunk-a",),
    }
    args[field] = value
    with pytest.raises(ValueError, match=field):
        await writer.persist(**args)


@pytest.mark.asyncio
@pytest.mark.parametrize("chunk_ids", [(), ("",), ("chunk-a", "chunk-a")])
async def test_manifest_writer_rejects_invalid_chunk_ids(chunk_ids):
    writer = PostgresChunkManifestWriter(database_url="postgresql://unused")
    with pytest.raises(ValueError, match="chunk_ids"):
        await writer.persist(
            tenant_id="tenant-a",
            doc_id="doc-a",
            doc_version_hash="hash-a",
            index_version="v1",
            chunk_ids=chunk_ids,
        )


@pytest.mark.asyncio
async def test_manifest_writer_sets_tenant_and_upserts_in_one_transaction(monkeypatch):
    import rag_ingest_worker.manifest as manifest_module

    execute = AsyncMock()

    class Transaction:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    class Connection:
        def transaction(self):
            return Transaction()

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def execute(self, query, params):
            await execute(query, params)

    class ConnectionFactory:
        @staticmethod
        async def connect(database_url):
            assert database_url == "postgresql://unused"
            return Connection()

    monkeypatch.setattr(manifest_module, "AsyncConnection", ConnectionFactory)
    writer = PostgresChunkManifestWriter(database_url="postgresql://unused")

    await writer.persist(
        tenant_id="tenant-a",
        doc_id="doc-a",
        doc_version_hash="hash-a",
        index_version="v1",
        chunk_ids=("chunk-a", "chunk-b"),
    )

    assert execute.await_count == 2
    first_query, first_params = execute.await_args_list[0].args
    assert "set_config('app.tenant_id'" in first_query
    assert first_params == ("tenant-a",)
    second_query, second_params = execute.await_args_list[1].args
    assert "INSERT INTO chunk_manifest" in second_query
    assert "ON CONFLICT" in second_query
    assert second_params == (
        "tenant-a",
        "doc-a",
        "hash-a",
        "v1",
        ["chunk-a", "chunk-b"],
    )
