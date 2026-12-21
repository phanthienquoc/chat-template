"""PostgreSQL integration coverage for the durable chunk manifest writer."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from psycopg import AsyncConnection, errors

from rag_ingest_worker.manifest import PostgresChunkManifestWriter


DATABASE_URL = os.getenv("RAG_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="set RAG_TEST_DATABASE_URL to a disposable PostgreSQL database with migrations applied",
)


async def provision_document(tenant_id: str, doc_id: str, version_hash: str | None = None) -> None:
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "INSERT INTO tenants (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING",
                (tenant_id,),
            )
            await connection.execute(
                """
                INSERT INTO documents (
                    tenant_id, doc_id, owner_id, filename, source_type
                ) VALUES (%s, %s, %s, %s, 'pdf')
                """,
                (tenant_id, doc_id, "integration-user", "source.pdf"),
            )
            if version_hash is not None:
                await connection.execute(
                    """
                    INSERT INTO document_versions (
                        tenant_id, doc_id, doc_version_hash, object_key, size_bytes
                    ) VALUES (%s, %s, %s, %s, 1)
                    """,
                    (tenant_id, doc_id, version_hash, f"{tenant_id}/{doc_id}/source"),
                )


async def read_manifest(tenant_id: str, doc_id: str, version_hash: str) -> tuple[str, ...] | None:
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            cursor = await connection.execute(
                """
                SELECT chunk_ids
                FROM chunk_manifest
                WHERE tenant_id = %s
                  AND doc_id = %s
                  AND doc_version_hash = %s
                  AND index_version = 'v1'
                """,
                (tenant_id, doc_id, version_hash),
            )
            row = await cursor.fetchone()
            return tuple(row[0]) if row is not None else None


@pytest.mark.asyncio
async def test_postgres_manifest_writer_enforces_version_fk_and_tenant_rls():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    version_hash = f"version-{uuid4().hex}"
    writer = PostgresChunkManifestWriter(database_url=DATABASE_URL or "")
    await provision_document(tenant_id, doc_id)

    # The real migration's composite FK must reject a manifest without its version row.
    with pytest.raises(errors.ForeignKeyViolation):
        await writer.persist(
            tenant_id=tenant_id,
            doc_id=doc_id,
            doc_version_hash=version_hash,
            index_version="v1",
            chunk_ids=("chunk-missing-version",),
        )

    await provision_document(tenant_id, doc_id + "-version", version_hash)
    version_doc_id = doc_id + "-version"
    await writer.persist(
        tenant_id=tenant_id,
        doc_id=version_doc_id,
        doc_version_hash=version_hash,
        index_version="v1",
        chunk_ids=("chunk-a", "chunk-b"),
    )

    assert await read_manifest(tenant_id, version_doc_id, version_hash) == (
        "chunk-a",
        "chunk-b",
    )
    assert await read_manifest(f"other-{uuid4().hex}", version_doc_id, version_hash) is None


@pytest.mark.asyncio
async def test_postgres_manifest_writer_replaces_same_full_key_idempotently():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    version_hash = f"version-{uuid4().hex}"
    await provision_document(tenant_id, doc_id, version_hash)
    writer = PostgresChunkManifestWriter(database_url=DATABASE_URL or "")

    await writer.persist(
        tenant_id=tenant_id,
        doc_id=doc_id,
        doc_version_hash=version_hash,
        index_version="v1",
        chunk_ids=("chunk-old-a", "chunk-old-b"),
    )
    await writer.persist(
        tenant_id=tenant_id,
        doc_id=doc_id,
        doc_version_hash=version_hash,
        index_version="v1",
        chunk_ids=("chunk-new-a",),
    )

    assert await read_manifest(tenant_id, doc_id, version_hash) == ("chunk-new-a",)
