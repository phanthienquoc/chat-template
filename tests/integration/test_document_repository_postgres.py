"""Disposable-PostgreSQL integration coverage for the F2.1 adapter slice."""

from __future__ import annotations

import asyncio
import os
from uuid import uuid4

import pytest
from psycopg import AsyncConnection
from psycopg.errors import NotNullViolation
from psycopg.rows import dict_row

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestStatus, SourceType
from rag_contracts.models import AclUpdate
from rag_contracts.ports.document_repository import DocumentCreate, DocumentVersionUnavailable
from rag_storage.postgres_repository import PostgresDocumentRepository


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


def tenant_context(tenant_id: str, subject: str = "owner-1") -> TenantContext:
    return TenantContext(
        issuer="https://issuer.example.test",
        subject=subject,
        tenant_id=tenant_id,
        audience="doc-service",
        scopes=frozenset({"rag:write", "rag:admin"}),
    )


@pytest.mark.asyncio
async def test_complete_upload_commits_job_and_outbox_once_for_retries():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "d" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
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
    kwargs = dict(
        tenant=tenant_context(tenant_id),
        doc_id=doc_id,
        schema_version="v1",
        index_version="v1",
        s3_uri=f"s3://rag-test/{tenant_id}/{doc_id}/source.pdf",
        expected_size_bytes=128,
        expected_checksum_sha256=checksum,
    )
    first = await repository.complete_upload(**kwargs)
    second = await repository.complete_upload(**kwargs)
    assert first.event_id == second.event_id
    assert first.idempotency_key == second.idempotency_key

    async with await AsyncConnection.connect(DATABASE_URL or "", row_factory=dict_row) as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            jobs = await connection.execute(
                "SELECT count(*) AS count FROM ingest_jobs WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )
            outbox = await connection.execute(
                """
                SELECT count(*) AS count FROM document_outbox
                WHERE tenant_id = %s AND doc_id = %s
                  AND event_type = 'document.ingest.requested'
                """,
                (tenant_id, doc_id),
            )
            assert (await jobs.fetchone())["count"] == 1
            assert (await outbox.fetchone())["count"] == 1


@pytest.mark.asyncio
async def test_acl_update_increments_both_revisions_and_writes_outbox_atomically():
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
            checksum_sha256="e" * 64,
            size_bytes=128,
        )
    )
    acl_revision, acl_version = await repository.update_acl(
        tenant=tenant_context(tenant_id),
        doc_id=doc_id,
        update=AclUpdate(
            visibility="group",
            allowed_groups=("finance",),
            classification="confidential",
        ),
    )
    assert acl_revision == 1
    assert acl_version == 1
    assert await repository.set_principal_groups(
        tenant_id=tenant_id, principal_id="finance-user", groups=("finance",)
    ) == 2
    groups, resolved_version = await repository.resolve_acl(tenant_id, "finance-user")
    assert groups == frozenset({"finance"})
    assert resolved_version == 2
    assert await repository.can_access(tenant_id, "finance-user", doc_id)

    async with await AsyncConnection.connect(DATABASE_URL or "", row_factory=dict_row) as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            cursor = await connection.execute(
                """
                SELECT count(*) AS count, max((payload->>'acl_revision')::bigint) AS revision
                FROM document_outbox
                WHERE tenant_id = %s AND doc_id = %s
                  AND event_type = 'document.acl.sync.requested'
                """,
                (tenant_id, doc_id),
            )
            row = await cursor.fetchone()
            assert row["count"] == 1
            assert row["revision"] == 1


@pytest.mark.asyncio
async def test_acl_update_rejects_non_owner_without_admin_scope():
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
            checksum_sha256="f" * 64,
            size_bytes=128,
        )
    )
    unauthorized = TenantContext(
        issuer="https://issuer.example.test",
        subject="other-user",
        tenant_id=tenant_id,
        audience="doc-service",
        scopes=frozenset({"rag:write"}),
    )
    with pytest.raises(PermissionError):
        await repository.update_acl(
            tenant=unauthorized,
            doc_id=doc_id,
            update=AclUpdate(visibility="org_public"),
        )


@pytest.mark.asyncio
async def test_outbox_claim_is_tenant_scoped_and_ack_requires_current_worker_lease():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "1" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.complete_upload(
        tenant=tenant_context(tenant_id),
        doc_id=doc_id,
        schema_version="v1",
        index_version="v1",
        s3_uri=f"s3://rag-test/{tenant_id}/{doc_id}/source.pdf",
        expected_size_bytes=64,
        expected_checksum_sha256=checksum,
    )

    # An ACL event for the same tenant must remain invisible to the ingest dispatcher.
    acl_event_id = f"evt-acl-{uuid4().hex}"
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                """
                INSERT INTO document_outbox (
                    event_id, tenant_id, doc_id, event_type, payload
                ) VALUES (%s, %s, %s, %s, '{}'::jsonb)
                """,
                (acl_event_id, tenant_id, doc_id, "document.acl.sync.requested"),
            )

    first_claim = await repository.claim_outbox(
        tenant_id=tenant_id, event_type="document.ingest.requested", worker_id="worker-a", limit=10, lease_seconds=60
    )
    assert len(first_claim) == 1
    event_id = first_claim[0].event_id
    assert not await repository.mark_outbox_delivered(
        tenant_id=tenant_id, event_id=event_id, worker_id="worker-b"
    )
    assert await repository.release_outbox(
        tenant_id=tenant_id, event_id=event_id, worker_id="worker-a", error="retry"
    )
    second_claim = await repository.claim_outbox(
        tenant_id=tenant_id, event_type="document.ingest.requested", worker_id="worker-b", limit=10, lease_seconds=60
    )
    assert [record.event_id for record in second_claim] == [event_id]
    assert not await repository.mark_outbox_delivered(
        tenant_id=tenant_id, event_id=event_id, worker_id="worker-a"
    )
    assert await repository.mark_outbox_delivered(
        tenant_id=tenant_id, event_id=event_id, worker_id="worker-b"
    )

    acl_claim = await repository.claim_outbox(
        tenant_id=tenant_id, event_type="document.acl.sync.requested",
        worker_id="acl-worker", limit=10, lease_seconds=60,
    )
    assert [record.event_id for record in acl_claim] == [acl_event_id]


@pytest.mark.asyncio
async def test_claim_outbox_rejects_empty_event_type():
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    with pytest.raises(ValueError, match="event_type"):
        await repository.claim_outbox(
            tenant_id="tenant-unused", event_type="  ", worker_id="worker",
        )


@pytest.mark.asyncio
async def test_acl_sync_lease_uses_monotonic_fence_and_owner_validation():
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
            checksum_sha256="2" * 64,
            size_bytes=64,
        )
    )
    first = await repository.acquire_acl_sync_lease(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="worker-a", lease_seconds=60
    )
    assert first is not None
    assert await repository.acquire_acl_sync_lease(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="worker-b", lease_seconds=60
    ) is None
    renewed = await repository.renew_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-a",
        fencing_token=first.fencing_token,
        lease_seconds=60,
    )
    assert renewed is not None
    assert renewed.fencing_token == first.fencing_token
    assert await repository.validate_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-a",
        fencing_token=first.fencing_token,
    ) == 0
    assert not await repository.release_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-b",
        fencing_token=first.fencing_token,
    )
    assert await repository.release_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-a",
        fencing_token=first.fencing_token,
    )
    second = await repository.acquire_acl_sync_lease(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="worker-b", lease_seconds=60
    )
    assert second is not None
    assert second.fencing_token > first.fencing_token
    assert await repository.validate_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-a",
        fencing_token=first.fencing_token,
    ) is None


@pytest.mark.asyncio
async def test_deletion_is_idempotent_bound_to_tenant_and_document():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "3" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.put_chunk_manifest(
        tenant_id, doc_id, checksum, "v1", ("chunk-a", "chunk-b")
    )
    first = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-once"
    )
    replay = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-once"
    )
    assert first.operation_id == replay.operation_id
    with pytest.raises(ValueError, match="already bound"):
        await repository.begin_deletion(
            tenant=tenant_context(tenant_id),
            doc_id=f"other-{doc_id}",
            idempotency_key="delete-once",
        )


@pytest.mark.asyncio
async def test_deletion_context_and_completion_require_all_source_steps():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "4" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.put_chunk_manifest(
        tenant_id, doc_id, checksum, "v1", ("chunk-exact-1", "chunk-exact-2")
    )
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-complete"
    )
    context = await repository.load_deletion_context(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert context.chunk_ids == ("chunk-exact-1", "chunk-exact-2")
    assert context.object_key == f"{tenant_id}/{doc_id}/source.pdf"
    with pytest.raises(ValueError, match="vector and object"):
        await repository.complete_deletion(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )
    await repository.record_deletion_step(
        tenant_id=tenant_id, operation_id=operation.operation_id, step="vectors"
    )
    await repository.record_deletion_step(
        tenant_id=tenant_id, operation_id=operation.operation_id, step="object"
    )
    completed = await repository.complete_deletion(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert completed.state == "DELETED"
    assert completed.vectors_deleted and completed.object_deleted
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.DELETED


@pytest.mark.asyncio
async def test_retryable_deletion_reuses_operation_and_keeps_document_fail_closed():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "5" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("chunk-a",))
    first = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-retry"
    )
    failed = await repository.fail_deletion(
        tenant_id=tenant_id, operation_id=first.operation_id, error="vector store timeout"
    )
    assert failed.state == "RETRYABLE"
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.DELETING
    retry = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-retry"
    )
    assert retry.operation_id == first.operation_id
    assert retry.state == "DELETING"


@pytest.mark.asyncio
async def test_deletion_idempotent_replay_still_requires_owner_or_admin():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "a" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("chunk-a",))
    first = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-auth-replay"
    )
    unauthorized = TenantContext(
        issuer="https://issuer.example.test",
        subject="intruder",
        tenant_id=tenant_id,
        audience="doc-service",
        scopes=frozenset({"rag:write"}),
    )

    with pytest.raises(PermissionError, match="owner or tenant admin"):
        await repository.begin_deletion(
            tenant=unauthorized, doc_id=doc_id, idempotency_key="delete-auth-replay"
        )

    progress = await repository.get_deletion_progress(
        tenant_id=tenant_id, doc_id=doc_id, idempotency_key="delete-auth-replay"
    )
    assert progress is not None
    assert progress.operation_id == first.operation_id
    assert progress.state == "DELETING"


@pytest.mark.asyncio
async def test_retryable_deletion_rejects_document_status_drift_without_reopening_it():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "b" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.transition_status(
        tenant_id=tenant_id,
        doc_id=doc_id,
        expected=(IngestStatus.UPLOADED,),
        target=IngestStatus.INDEXED,
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("chunk-a",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-retry-drift"
    )
    await repository.fail_deletion(
        tenant_id=tenant_id, operation_id=operation.operation_id, error="temporary failure"
    )

    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "UPDATE documents SET status = 'UPLOADED' WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )

    with pytest.raises(ValueError, match="document must remain DELETING"):
        await repository.begin_deletion(
            tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-retry-drift"
        )

    progress = await repository.get_deletion_progress(
        tenant_id=tenant_id, doc_id=doc_id, idempotency_key="delete-retry-drift"
    )
    assert progress is not None
    assert progress.state == "RETRYABLE"
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.UPLOADED


@pytest.mark.asyncio
async def test_deletion_authorization_failure_does_not_change_document_or_tenant_epoch():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "6" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    unauthorized = TenantContext(
        issuer="https://issuer.example.test",
        subject="not-owner",
        tenant_id=tenant_id,
        audience="doc-service",
        scopes=frozenset({"rag:write"}),
    )
    with pytest.raises(PermissionError):
        await repository.begin_deletion(
            tenant=unauthorized, doc_id=doc_id, idempotency_key="unauthorized-delete"
        )
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.UPLOADED


@pytest.mark.asyncio
async def test_csv_deletion_drops_only_server_generated_view_and_table_atomically():
    import hashlib

    from psycopg import sql

    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "7" * 64
    dataset_id = doc_id
    digest = hashlib.sha256(f"{tenant_id}\0{dataset_id}".encode()).hexdigest()[:24]
    base_name = f"csv_data_{digest}"
    view_name = f"csv_dataset_{digest}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="sales.csv",
            source_type=SourceType.CSV,
            object_key=f"{tenant_id}/{doc_id}/sales.csv",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.transition_status(
        tenant_id=tenant_id, doc_id=doc_id,
        expected=(IngestStatus.UPLOADED,), target=IngestStatus.INDEXED,
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("csv-chunk",))
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                sql.SQL("CREATE TABLE {} (id integer)").format(sql.Identifier("public", base_name))
            )
            await connection.execute(
                sql.SQL("CREATE VIEW {} AS SELECT * FROM {}").format(
                    sql.Identifier("public", view_name),
                    sql.Identifier("public", base_name),
                )
            )
            await connection.execute(
                """
                INSERT INTO csv_datasets (
                    tenant_id, dataset_id, doc_id, owner_id, visibility,
                    schema_version, table_name
                ) VALUES (%s, %s, %s, %s, 'private', 'v1', %s)
                """,
                (tenant_id, dataset_id, doc_id, "owner-1", view_name),
            )

    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="csv-delete"
    )
    result = await repository.delete_csv_dataset_atomic(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert result.csv_dataset_deleted

    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            registry = await connection.execute(
                "SELECT count(*) FROM csv_datasets WHERE tenant_id = %s AND dataset_id = %s",
                (tenant_id, dataset_id),
            )
            assert (await registry.fetchone())[0] == 0
            view = await connection.execute(
                "SELECT to_regclass(%s)", (f"public.{view_name}",)
            )
            assert (await view.fetchone())[0] is None
            table = await connection.execute(
                "SELECT to_regclass(%s)", (f"public.{base_name}",)
            )
            assert (await table.fetchone())[0] is None


@pytest.mark.asyncio
async def test_create_document_rolls_back_parent_when_version_insert_fails():
    tenant_id = f"rollback-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")

    with pytest.raises(NotNullViolation):
        await repository.create_document(
            DocumentCreate(
                tenant_id=tenant_id,
                doc_id=doc_id,
                owner_id="owner-1",
                filename="rollback.pdf",
                source_type=SourceType.PDF,
                object_key=None,  # type: ignore[arg-type] -- force NOT NULL failure after document insert
                checksum_sha256="f" * 64,
                size_bytes=64,
            )
        )

    async with await AsyncConnection.connect(
        DATABASE_URL or "", row_factory=dict_row
    ) as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            documents = await connection.execute(
                "SELECT count(*) AS count FROM documents WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )
            tenants = await connection.execute(
                "SELECT count(*) AS count FROM tenants WHERE tenant_id = %s",
                (tenant_id,),
            )
            assert (await documents.fetchone())["count"] == 0
            assert (await tenants.fetchone())["count"] == 0


@pytest.mark.asyncio
async def test_force_rls_hides_rows_and_blocks_updates_without_tenant_context():
    tenant_id = f"rls-{uuid4().hex}"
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
            checksum_sha256="e" * 64,
            size_bytes=64,
        )
    )

    async with await AsyncConnection.connect(
        DATABASE_URL or "", row_factory=dict_row
    ) as connection:
        async with connection.transaction():
            visible = await connection.execute(
                "SELECT count(*) AS count FROM documents WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )
            assert (await visible.fetchone())["count"] == 0
            updated = await connection.execute(
                "UPDATE documents SET filename = 'tampered.pdf' "
                "WHERE tenant_id = %s AND doc_id = %s RETURNING doc_id",
                (tenant_id, doc_id),
            )
            assert await updated.fetchone() is None

    stored = await repository.get_document(tenant_id, doc_id)
    assert stored is not None
    assert stored.filename == "source.pdf"


@pytest.mark.asyncio
async def test_complete_deletion_rolls_back_operation_when_document_is_not_deleting():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "8" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.transition_status(
        tenant_id=tenant_id,
        doc_id=doc_id,
        expected=(IngestStatus.UPLOADED,),
        target=IngestStatus.INDEXED,
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("chunk-a",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id),
        doc_id=doc_id,
        idempotency_key="delete-state-conflict",
    )
    await repository.record_deletion_step(
        tenant_id=tenant_id, operation_id=operation.operation_id, step="vectors"
    )
    await repository.record_deletion_step(
        tenant_id=tenant_id, operation_id=operation.operation_id, step="object"
    )

    # Simulate a concurrent or out-of-band status transition before finalization.
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "UPDATE documents SET status = 'UPLOADED' WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )

    with pytest.raises(ValueError, match="document must remain DELETING"):
        await repository.complete_deletion(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )

    progress = await repository.get_deletion_progress(
        tenant_id=tenant_id, doc_id=doc_id, idempotency_key="delete-state-conflict"
    )
    assert progress is not None
    assert progress.state == "DELETING"
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.UPLOADED


@pytest.mark.asyncio
async def test_fail_deletion_rejects_document_status_drift_without_mutating_operation():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "9" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/source.pdf",
            checksum_sha256=checksum,
            size_bytes=64,
        )
    )
    await repository.transition_status(
        tenant_id=tenant_id,
        doc_id=doc_id,
        expected=(IngestStatus.UPLOADED,),
        target=IngestStatus.INDEXED,
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("chunk-a",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id),
        doc_id=doc_id,
        idempotency_key="delete-failure-state-conflict",
    )

    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "UPDATE documents SET status = 'UPLOADED' WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )

    with pytest.raises(ValueError, match="document must remain DELETING"):
        await repository.fail_deletion(
            tenant_id=tenant_id,
            operation_id=operation.operation_id,
            error="simulated deletion failure",
        )

    progress = await repository.get_deletion_progress(
        tenant_id=tenant_id,
        doc_id=doc_id,
        idempotency_key="delete-failure-state-conflict",
    )
    assert progress is not None
    assert progress.state == "DELETING"
    assert await repository.get_status(tenant_id, doc_id) is IngestStatus.UPLOADED


@pytest.mark.asyncio
async def test_acl_sync_lease_release_preserves_monotonic_fencing_token():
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
            checksum_sha256="a" * 64,
            size_bytes=64,
        )
    )

    first = await repository.acquire_acl_sync_lease(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="worker-one"
    )
    assert first is not None
    assert await repository.release_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-one",
        fencing_token=first.fencing_token,
    )

    second = await repository.acquire_acl_sync_lease(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="worker-two"
    )
    assert second is not None
    assert second.fencing_token > first.fencing_token
    assert not await repository.release_acl_sync_lease(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="worker-one",
        fencing_token=first.fencing_token,
    )



@pytest.mark.asyncio
async def test_concurrent_principal_group_replacements_are_serialized():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    principal_id = f"principal-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id,
            doc_id=doc_id,
            owner_id="owner-1",
            filename="groups.pdf",
            source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/groups.pdf",
            checksum_sha256="d" * 64,
            size_bytes=64,
        )
    )

    first_groups = ("finance", "ops")
    second_groups = ("engineering", "legal")
    versions = await asyncio.gather(
        repository.set_principal_groups(
            tenant_id=tenant_id, principal_id=principal_id, groups=first_groups
        ),
        repository.set_principal_groups(
            tenant_id=tenant_id, principal_id=principal_id, groups=second_groups
        ),
    )

    groups, acl_version = await repository.resolve_acl(tenant_id, principal_id)
    assert groups in {
        frozenset(first_groups),
        frozenset(second_groups),
    }
    assert sorted(versions) == [1, 2]
    assert acl_version == 2


@pytest.mark.asyncio
async def test_qa0030_deletion_snapshot_enumerates_all_index_manifests_and_resource_progress():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "d" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(DocumentCreate(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
        filename="source.pdf", source_type=SourceType.PDF,
        object_key=f"{tenant_id}/{doc_id}/{checksum}.pdf",
        checksum_sha256=checksum, size_bytes=64,
    ))
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "index-a", ("a1", "a2"))
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "index-b", ("b1",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="qa0030-snapshot"
    )

    snapshot = await repository.load_deletion_snapshot(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert snapshot.tenant_id == tenant_id
    assert snapshot.doc_id == doc_id
    assert len(snapshot.versions) == 1
    version = snapshot.versions[0]
    assert version.doc_version_hash == checksum
    assert version.object_key == f"{tenant_id}/{doc_id}/{checksum}.pdf"
    assert {(m.index_version, m.chunk_ids) for m in version.manifests} == {
        ("index-a", ("a1", "a2")), ("index-b", ("b1",)),
    }

    # The persisted operation snapshot is immutable on retry; later manifests
    # must not silently expand the resource set already authorized for deletion.
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "index-c", ("c1",))
    replay = await repository.load_deletion_snapshot(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert replay == snapshot

    progress = await repository.list_deletion_resource_progress(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert {(item.resource_type, item.resource_key, item.completed) for item in progress} == {
        ("vectors", f"{checksum}:index-a", False),
        ("vectors", f"{checksum}:index-b", False),
        ("object", f"{tenant_id}/{doc_id}/{checksum}.pdf", False),
    }
    await repository.record_deletion_resource_completed(
        tenant_id=tenant_id, operation_id=operation.operation_id,
        resource_type="vectors", resource_key=f"{checksum}:index-a",
    )
    replay_progress = await repository.list_deletion_resource_progress(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert next(p for p in replay_progress if p.resource_key == f"{checksum}:index-a").completed
    assert not next(p for p in replay_progress if p.resource_key == f"{checksum}:index-b").completed


@pytest.mark.asyncio
async def test_qa0030_deletion_snapshot_fails_closed_when_a_version_has_no_manifest():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "e" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(DocumentCreate(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
        filename="never-indexed.pdf", source_type=SourceType.PDF,
        object_key=f"{tenant_id}/{doc_id}/{checksum}.pdf",
        checksum_sha256=checksum, size_bytes=64,
    ))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id,
        idempotency_key="qa0030-missing-manifest",
    )
    with pytest.raises(ValueError, match="no authoritative chunk manifest"):
        await repository.load_deletion_snapshot(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )


@pytest.mark.asyncio
async def test_qa0030_generic_progress_cannot_bypass_atomic_csv_cleanup():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "f" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(DocumentCreate(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
        filename="source.pdf", source_type=SourceType.PDF,
        object_key=f"{tenant_id}/{doc_id}/{checksum}.pdf",
        checksum_sha256=checksum, size_bytes=64,
    ))
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "index-a", ("chunk-a",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id,
        idempotency_key="qa0030-csv-progress-guard",
    )
    await repository.load_deletion_snapshot(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    with pytest.raises(ValueError, match="restricted to vectors/object"):
        await repository.record_deletion_resource_completed(
            tenant_id=tenant_id, operation_id=operation.operation_id,
            resource_type="csv_dataset", resource_key="dataset-1",
        )


@pytest.mark.asyncio
async def test_qa0030_snapshot_replay_rejects_operation_document_mismatch():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "1" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(DocumentCreate(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
        filename="source.pdf", source_type=SourceType.PDF,
        object_key=f"{tenant_id}/{doc_id}/{checksum}.pdf",
        checksum_sha256=checksum, size_bytes=64,
    ))
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "index-a", ("chunk-a",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id,
        idempotency_key="qa0030-snapshot-doc-mismatch",
    )
    await repository.load_deletion_snapshot(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    connection, transaction = await repository._tenant_connection(tenant_id)
    try:
        await connection.execute(
            """UPDATE document_deletion_snapshots SET snapshot = jsonb_set(
                   snapshot, '{doc_id}', to_jsonb(%s::text))
               WHERE tenant_id = %s AND operation_id = %s""",
            ("other-document", tenant_id, operation.operation_id),
        )
        await repository._close(connection, transaction)
    except BaseException as exc:
        await repository._close(connection, transaction, exc)
        raise
    with pytest.raises(ValueError, match="does not match its operation"):
        await repository.load_deletion_snapshot(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )


@pytest.mark.asyncio
async def test_qa0030_snapshot_replay_rejects_duplicate_version_identity():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "2" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(DocumentCreate(
        tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
        filename="source.pdf", source_type=SourceType.PDF,
        object_key=f"{tenant_id}/{doc_id}/{checksum}.pdf",
        checksum_sha256=checksum, size_bytes=64,
    ))
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "index-a", ("chunk-a",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id,
        idempotency_key="qa0030-duplicate-version",
    )
    await repository.load_deletion_snapshot(tenant_id=tenant_id, operation_id=operation.operation_id)
    connection, transaction = await repository._tenant_connection(tenant_id)
    try:
        await connection.execute(
            "UPDATE document_deletion_snapshots SET snapshot = jsonb_set(snapshot, '{versions}', (snapshot->'versions') || jsonb_build_array(snapshot->'versions'->0)) WHERE tenant_id = %s AND operation_id = %s",
            (tenant_id, operation.operation_id),
        )
        await repository._close(connection, transaction)
    except BaseException as exc:
        await repository._close(connection, transaction, exc)
        raise
    with pytest.raises(ValueError, match="duplicate version resources"):
        await repository.load_deletion_snapshot(tenant_id=tenant_id, operation_id=operation.operation_id)


@pytest.mark.asyncio
async def test_current_version_pointer_and_bounded_document_listing():
    tenant_id = f"it-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    for index in range(3):
        doc_id = f"doc-{index:02d}"
        await repository.create_document(
            DocumentCreate(
                tenant_id=tenant_id,
                doc_id=doc_id,
                owner_id="owner-1",
                filename=f"{doc_id}.pdf",
                source_type=SourceType.PDF,
                object_key=f"{tenant_id}/{doc_id}/{doc_id}.pdf",
                checksum_sha256=f"{index + 1:064x}",
                size_bytes=64,
            )
        )

    page = await repository.list_documents(tenant_id, limit=2)
    assert [item.doc_id for item in page.documents] == ["doc-00", "doc-01"]
    assert page.truncated is True
    assert len(page.documents) == 2

    last_page = await repository.list_documents(tenant_id, limit=3)
    assert [item.doc_id for item in last_page.documents] == ["doc-00", "doc-01", "doc-02"]
    assert last_page.truncated is False

    assert (await repository.get_document(tenant_id, "doc-01")).doc_version_hash == f"{2:064x}"


@pytest.mark.asyncio
async def test_document_listing_validates_limit_and_is_tenant_scoped():
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    for invalid in (0, -1, 501):
        with pytest.raises(ValueError, match="limit"):
            await repository.list_documents("tenant-unused", limit=invalid)
    assert (await repository.list_documents(f"other-{uuid4().hex}")).documents == ()


@pytest.mark.asyncio
async def test_get_document_uses_pointer_not_timestamp_or_hash_order():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    first_hash = "a" * 64
    second_hash = "f" * 64
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
            filename="versioned.pdf", source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/first.pdf",
            checksum_sha256=first_hash, size_bytes=64,
        )
    )
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            await connection.execute(
                """
                INSERT INTO document_versions
                    (tenant_id, doc_id, doc_version_hash, object_key, size_bytes, status)
                VALUES (%s, %s, %s, %s, %s, 'UPLOADED')
                """,
                (tenant_id, doc_id, second_hash, f"{tenant_id}/{doc_id}/second.pdf", 96),
            )
            await connection.execute(
                "UPDATE documents SET current_version_hash = %s WHERE tenant_id = %s AND doc_id = %s",
                (first_hash, tenant_id, doc_id),
            )
    selected = await repository.get_document(tenant_id, doc_id)
    assert selected is not None
    assert selected.doc_version_hash == first_hash


@pytest.mark.asyncio
async def test_unresolved_legacy_current_version_fails_closed():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
            filename="legacy.pdf", source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/legacy.pdf",
            checksum_sha256="9" * 64, size_bytes=64,
        )
    )
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            await connection.execute(
                "UPDATE documents SET current_version_hash = NULL WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )
    with pytest.raises(DocumentVersionUnavailable):
        await repository.get_document(tenant_id, doc_id)
    with pytest.raises(DocumentVersionUnavailable):
        await repository.list_documents(tenant_id)


@pytest.mark.asyncio
async def test_load_deletion_context_uses_current_pointer_not_newer_timestamp():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    first_hash = "a" * 64
    second_hash = "f" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
            filename="versioned.pdf", source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/first.pdf",
            checksum_sha256=first_hash, size_bytes=64,
        )
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, first_hash, "v1", ("current-chunk",))
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            await connection.execute(
                """
                INSERT INTO document_versions
                    (tenant_id, doc_id, doc_version_hash, object_key, size_bytes, status, created_at)
                VALUES (%s, %s, %s, %s, %s, 'UPLOADED', now() + interval '1 day')
                """,
                (tenant_id, doc_id, second_hash, f"{tenant_id}/{doc_id}/newer-audit-time.pdf", 96),
            )
            await connection.execute(
                "UPDATE documents SET current_version_hash = %s WHERE tenant_id = %s AND doc_id = %s",
                (first_hash, tenant_id, doc_id),
            )
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-pointer-version"
    )
    context = await repository.load_deletion_context(
        tenant_id=tenant_id, operation_id=operation.operation_id
    )
    assert context.doc_version_hash == first_hash
    assert context.object_key == f"{tenant_id}/{doc_id}/first.pdf"
    assert context.chunk_ids == ("current-chunk",)


@pytest.mark.asyncio
async def test_load_deletion_context_fails_closed_for_unresolved_current_pointer():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    checksum = "c" * 64
    repository = PostgresDocumentRepository(database_url=DATABASE_URL or "")
    await repository.create_document(
        DocumentCreate(
            tenant_id=tenant_id, doc_id=doc_id, owner_id="owner-1",
            filename="legacy.pdf", source_type=SourceType.PDF,
            object_key=f"{tenant_id}/{doc_id}/legacy.pdf",
            checksum_sha256=checksum, size_bytes=64,
        )
    )
    await repository.put_chunk_manifest(tenant_id, doc_id, checksum, "v1", ("legacy-chunk",))
    operation = await repository.begin_deletion(
        tenant=tenant_context(tenant_id), doc_id=doc_id, idempotency_key="delete-unresolved-pointer"
    )
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            await connection.execute(
                "UPDATE documents SET current_version_hash = NULL WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, doc_id),
            )
    with pytest.raises(DocumentVersionUnavailable):
        await repository.load_deletion_context(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )
