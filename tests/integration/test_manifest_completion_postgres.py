"""Disposable-PostgreSQL tests for manifest enumeration and atomic INDEXED completion."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from psycopg import AsyncConnection
from psycopg.errors import RaiseException
from psycopg.rows import dict_row

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestStatus, SourceType
from rag_contracts.ports.document_repository import DocumentCreate
from rag_storage import PostgresDocumentRepository

DATABASE_URL = os.getenv("RAG_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="set RAG_TEST_DATABASE_URL to a disposable PostgreSQL database with migrations applied",
)


async def create_queued_job(repository, tenant_id: str, doc_id: str, checksum: str):
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=128,
        )
    )
    return await repository.complete_upload(
        tenant=TenantContext(
            issuer="https://issuer.example.test",
            subject="owner-1",
            tenant_id=tenant_id,
            audience="doc-service",
            scopes=frozenset({"rag:write"}),
        ),
        doc_id=doc_id,
        schema_version="v1",
        index_version="index-v1",
        s3_uri=f"s3://rag-test/{tenant_id}/{doc_id}/source.pdf",
        expected_size_bytes=128,
        expected_checksum_sha256=checksum,
    )


@pytest.mark.asyncio
async def test_complete_ingest_persists_manifest_and_indexes_document_version_and_job():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "a" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)

    result = await repository.complete_ingest(
        tenant_id, doc_id, job.event_id, checksum, "index-v1", ("chunk-1", "chunk-2")
    )

    assert result.already_completed is False
    assert job.doc_version_hash == checksum
    assert job.index_version == "index-v1"
    assert result.manifest.chunk_ids == ("chunk-1", "chunk-2")
    assert await repository.get_chunk_manifest(tenant_id, doc_id, checksum, "index-v1") == (
        "chunk-1", "chunk-2"
    )
    manifests = await repository.list_chunk_manifests(tenant_id, doc_id)
    assert len(manifests) == 1
    assert manifests[0] == result.manifest

    async with await AsyncConnection.connect(DATABASE_URL or "", row_factory=dict_row) as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            rows = await connection.execute(
                """
                SELECT d.status AS document_status, v.status AS version_status,
                       j.state AS job_status, j.doc_version_hash, j.index_version
                FROM documents d
                JOIN document_versions v USING (tenant_id, doc_id)
                JOIN ingest_jobs j ON j.tenant_id = d.tenant_id AND j.doc_id = d.doc_id
                WHERE d.tenant_id = %s AND d.doc_id = %s AND j.event_id = %s
                """,
                (tenant_id, doc_id, job.event_id),
            )
            row = await rows.fetchone()
            assert row == {
                "document_status": IngestStatus.INDEXED.value,
                "version_status": IngestStatus.INDEXED.value,
                "job_status": IngestStatus.INDEXED.value,
                "doc_version_hash": checksum,
                "index_version": "index-v1",
            }


@pytest.mark.asyncio
async def test_complete_ingest_identical_replay_is_idempotent_and_conflict_is_rejected():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "b" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)
    args = (tenant_id, doc_id, job.event_id, checksum, "index-v1", ("chunk-a", "chunk-b"))

    first = await repository.complete_ingest(*args)
    replay = await repository.complete_ingest(*args)

    assert first.already_completed is False
    assert replay.already_completed is True
    assert replay.manifest == first.manifest
    with pytest.raises(ValueError, match="conflicting manifest"):
        await repository.complete_ingest(
            tenant_id, doc_id, job.event_id, checksum, "index-v1", ("different-chunk",)
        )
    assert await repository.get_chunk_manifest(tenant_id, doc_id, checksum, "index-v1") == (
        "chunk-a", "chunk-b"
    )


@pytest.mark.asyncio
async def test_complete_ingest_rejects_stale_event_and_does_not_write_manifest():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "c" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)

    with pytest.raises(KeyError, match="exact document"):
        await repository.complete_ingest(
            tenant_id, doc_id, f"stale-{job.event_id}", checksum, "index-v1", ("chunk-1",)
        )

    assert await repository.get_chunk_manifest(tenant_id, doc_id, checksum, "index-v1") is None
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.QUEUED


@pytest.mark.asyncio
async def test_complete_ingest_rejects_event_bound_to_another_index_version():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "9" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)

    with pytest.raises(ValueError, match="index version"):
        await repository.complete_ingest(
            tenant_id, doc_id, job.event_id, checksum, "index-v2", ("chunk-1",)
        )

    assert await repository.get_chunk_manifest(tenant_id, doc_id, checksum, "index-v1") is None
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.QUEUED


@pytest.mark.asyncio
async def test_complete_ingest_rejects_event_bound_to_another_document_version():
    tenant_id, doc_id = f"it-{uuid4().hex}", f"doc-{uuid4().hex}"
    original_hash, replacement_hash = "f" * 64, "0" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, original_hash)

    async with await AsyncConnection.connect(DATABASE_URL or "", row_factory=dict_row) as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            await connection.execute(
                """
                INSERT INTO document_versions (
                    tenant_id, doc_id, doc_version_hash, object_key, size_bytes, status
                ) VALUES (%s, %s, %s, %s, 128, 'QUEUED')
                """,
                (tenant_id, doc_id, replacement_hash, f"{tenant_id}/{doc_id}/replacement.pdf"),
            )

    with pytest.raises(ValueError, match="not bound"):
        await repository.complete_ingest(
            tenant_id, doc_id, job.event_id, replacement_hash, "index-v1", ("chunk-new",)
        )

    assert await repository.get_chunk_manifest(
        tenant_id, doc_id, replacement_hash, "index-v1"
    ) is None
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.QUEUED


@pytest.mark.asyncio
async def test_complete_ingest_rejects_deletion_race_without_partial_writes():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "d" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)

    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            await connection.execute(
                "UPDATE documents SET status = 'DELETING' WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )

    with pytest.raises(ValueError, match="deleting"):
        await repository.complete_ingest(
            tenant_id, doc_id, job.event_id, checksum, "index-v1", ("chunk-1",)
        )

    assert await repository.get_chunk_manifest(tenant_id, doc_id, checksum, "index-v1") is None
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.DELETING


@pytest.mark.asyncio
async def test_complete_ingest_rolls_back_manifest_and_lifecycle_when_job_update_fails():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "e" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)
    suffix = uuid4().hex
    function_name = f"reject_indexed_{suffix}"
    trigger_name = f"reject_indexed_{suffix}"

    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                f"""
                CREATE FUNCTION {function_name}() RETURNS trigger LANGUAGE plpgsql AS $
                BEGIN
                    IF NEW.state = 'INDEXED' THEN
                        RAISE EXCEPTION 'forced ingest completion failure';
                    END IF;
                    RETURN NEW;
                END;
                $
                """
            )
            await connection.execute(
                f"CREATE TRIGGER {trigger_name} BEFORE UPDATE ON ingest_jobs "
                f"FOR EACH ROW EXECUTE FUNCTION {function_name}()"
            )

    try:
        with pytest.raises(RaiseException, match="forced ingest completion failure"):
            await repository.complete_ingest(
                tenant_id, doc_id, job.event_id, checksum, "index-v1", ("chunk-1",)
            )
    finally:
        async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
            async with connection.transaction():
                await connection.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON ingest_jobs")
                await connection.execute(f"DROP FUNCTION IF EXISTS {function_name}()")

    assert await repository.get_chunk_manifest(tenant_id, doc_id, checksum, "index-v1") is None
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.QUEUED


@pytest.mark.asyncio
async def test_list_chunk_manifests_is_tenant_and_document_scoped():
    tenant_id, other_tenant = f"it-{uuid4().hex}", f"other-{uuid4().hex}"
    doc_id, other_doc = f"doc-{uuid4().hex}", f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(tenant_id, doc_id, "owner-1", "one.pdf", SourceType.PDF,
                       f"{tenant_id}/{doc_id}/one.pdf", "1" * 64, 64)
    )
    await repository.create_document(
        DocumentCreate(tenant_id, other_doc, "owner-1", "two.pdf", SourceType.PDF,
                       f"{tenant_id}/{other_doc}/two.pdf", "2" * 64, 64)
    )
    await repository.create_document(
        DocumentCreate(other_tenant, doc_id, "owner-2", "three.pdf", SourceType.PDF,
                       f"{other_tenant}/{doc_id}/three.pdf", "3" * 64, 64)
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, "1" * 64, "index-v1", ("own-v1",))
    # Identical retries are safe, but the immutable identity cannot be rebound.
    await repository.put_chunk_manifest(tenant_id, doc_id, "1" * 64, "index-v1", ("own-v1",))
    with pytest.raises(ValueError, match="conflicting immutable chunk manifest"):
        await repository.put_chunk_manifest(
            tenant_id, doc_id, "1" * 64, "index-v1", ("replacement-id",)
        )
    await repository.put_chunk_manifest(tenant_id, doc_id, "1" * 64, "index-v2", ("own-v2",))
    await repository.put_chunk_manifest(tenant_id, other_doc, "2" * 64, "index-v1", ("other-doc",))
    await repository.put_chunk_manifest(other_tenant, doc_id, "3" * 64, "index-v1", ("other-tenant",))

    manifests = await repository.list_chunk_manifests(tenant_id, doc_id)
    assert len(manifests) == 2
    assert {manifest.index_version for manifest in manifests} == {"index-v1", "index-v2"}
    assert all(manifest.tenant_id == tenant_id for manifest in manifests)
    assert all(manifest.doc_id == doc_id for manifest in manifests)
    assert {manifest.chunk_ids for manifest in manifests} == {("own-v1",), ("own-v2",)}


@pytest.mark.asyncio
async def test_legacy_idempotent_upload_replay_backfills_durable_outbox_identity():
    tenant_id, doc_id, checksum = f"it-{uuid4().hex}", f"doc-{uuid4().hex}", "7" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    job = await create_queued_job(repository, tenant_id, doc_id, checksum)

    # Simulate a pre-migration event whose database identity and queued payload
    # do not yet carry the immutable document/index routing fields.
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                """
                UPDATE ingest_jobs
                SET doc_version_hash = NULL, index_version = NULL
                WHERE tenant_id = %s AND event_id = %s
                """,
                (tenant_id, job.event_id),
            )
            await connection.execute(
                """
                UPDATE document_outbox
                SET payload = payload - 'doc_version_hash' - 'index_version'
                WHERE tenant_id = %s AND event_id = %s
                """,
                (tenant_id, job.event_id),
            )

    # A legacy event must not reach the worker with missing immutable identity.
    assert await repository.claim_outbox(
        tenant_id=tenant_id,
        event_type="document.ingest.requested",
        worker_id=f"worker-before-replay-{uuid4().hex}",
    ) == []

    replay = await repository.complete_upload(
        tenant=TenantContext(
            issuer="https://issuer.example.test",
            subject="owner-1",
            tenant_id=tenant_id,
            audience="doc-service",
            scopes=frozenset({"rag:write"}),
        ),
        doc_id=doc_id,
        schema_version="v1",
        index_version="index-v1",
        s3_uri=f"s3://rag-test/{tenant_id}/{doc_id}/source.pdf",
        expected_size_bytes=128,
        expected_checksum_sha256=checksum,
    )

    assert replay.event_id == job.event_id
    assert replay.doc_version_hash == checksum
    assert replay.index_version == "index-v1"

    claimed = await repository.claim_outbox(
        tenant_id=tenant_id,
        event_type="document.ingest.requested",
        worker_id=f"worker-{uuid4().hex}",
    )
    assert len(claimed) == 1
    assert claimed[0].event_id == job.event_id
    assert claimed[0].payload["doc_version_hash"] == checksum
    assert claimed[0].payload["index_version"] == "index-v1"
