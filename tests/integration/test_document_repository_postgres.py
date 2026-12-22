"""Disposable-PostgreSQL integration coverage for the F2.1 adapter slice."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from psycopg import AsyncConnection
from psycopg.rows import dict_row

from rag_contracts.events import IngestStatus, SourceType
from rag_contracts.ports.document_repository import DocumentCreate
from rag_doc_service.postgres_repository import PostgresDocumentRepository


DATABASE_URL = os.getenv("RAG_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="set RAG_TEST_DATABASE_URL to a disposable PostgreSQL database with migrations applied",
)


@pytest.mark.asyncio
async def test_create_document_atomically_persists_document_version_and_owner_acl():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "a" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")

    created = await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="policy.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/policy.pdf",
            checksum_sha256=checksum,
            size_bytes=128,
        )
    )

    assert created.tenant_id == tenant_id
    assert created.doc_id == doc_id
    assert created.owner_id == "owner-1"
    assert created.doc_version_hash == checksum
    assert created.status is IngestStatus.UPLOADED
    assert created.visibility == "private"
    assert created.acl_revision == 0

    async with await AsyncConnection.connect(DATABASE_URL or "", row_factory=dict_row) as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            for table in ("documents", "document_versions", "document_acl"):
                cursor = await connection.execute(
                    f"SELECT count(*) AS count FROM {table} WHERE tenant_id = %s AND doc_id = %s",
                    (tenant_id, doc_id),
                )
                assert (await cursor.fetchone())["count"] == 1


@pytest.mark.asyncio
async def test_repository_reads_are_tenant_scoped_and_status_is_compare_and_set():
    tenant_id = f"it-{uuid4().hex}"
    other_tenant = f"other-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.csv",
            source_type=SourceType.CSV,
            object_key=f"{tenant_id}/{doc_id}/source.csv",
            checksum_sha256="b" * 64,
            size_bytes=32,
        )
    )

    assert await repository.get_document(other_tenant, doc_id) is None
    assert await repository.transition_status(
        tenant_id=tenant_id,
        doc_id=doc_id,
        expected=(IngestStatus.UPLOADED,),
        target=IngestStatus.QUEUED,
    )
    assert not await repository.transition_status(
        tenant_id=tenant_id,
        doc_id=doc_id,
        expected=(IngestStatus.UPLOADED,),
        target=IngestStatus.INDEXED,
    )
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.QUEUED


@pytest.mark.asyncio
async def test_manifest_writer_rejects_empty_or_duplicate_ids_and_preserves_fk():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256="c" * 64,
            size_bytes=64,
        )
    )

    with pytest.raises(ValueError):
        await repository.put_chunk_manifest(tenant_id, doc_id, "c" * 64, "v1", ())
    with pytest.raises(ValueError):
        await repository.put_chunk_manifest(
            tenant_id, doc_id, "c" * 64, "v1", ("chunk-1", "chunk-1")
        )

    await repository.put_chunk_manifest(
        tenant_id, doc_id, "c" * 64, "v1", ("chunk-1", "chunk-2")
    )
    assert await repository.get_chunk_manifest(tenant_id, doc_id, "c" * 64, "v1") == (
        "chunk-1",
        "chunk-2",
    )
    assert await repository.get_chunk_manifest(
        f"other-{uuid4().hex}", doc_id, "c" * 64, "v1"
    ) is None
