from dataclasses import replace

import pytest

from rag_contracts.events import IngestStatus, SourceType
from rag_contracts.ports.document_repository import AclSyncLease, DocumentSnapshot, OutboxRecord
from rag_ingest_worker.acl_metadata_sync import AclMetadataSyncProcessor
from rag_ingest_worker.acl_outbox_consumer import AclOutboxConsumer


def document(revision=2):
    return DocumentSnapshot(
        tenant_id="tenant-a", doc_id="doc-a", owner_id="owner-a", filename="report.pdf",
        source_type=SourceType.PDF, object_key="tenant-a/doc-a/report.pdf",
        checksum_sha256="a" * 64, size_bytes=10, status=IngestStatus.INDEXED,
        event_id="event-a", visibility="group", allowed_users=("user-b",),
        allowed_groups=("finance",), classification="confidential",
        acl_revision=revision, doc_version_hash="a" * 64,
    )


def event(owner="worker-a", **overrides):
    payload = {"tenant_id": "tenant-a", "doc_id": "doc-a",
               "doc_version_hash": "a" * 64, "index_version": "v1",
               "acl_revision": 1, "tenant_acl_version": 3}
    payload.update(overrides)
    return OutboxRecord(
        event_id="outbox-a", tenant_id="tenant-a",
        event_type="document.acl.sync.requested", payload=payload,
        created_at="2026-12-22T00:00:00Z", attempts=0,
        lease_owner=owner, lease_until="2026-12-22T00:01:00Z",
    )


class FakeRepository:
    def __init__(self, ids=("chunk-1", "chunk-2"), revision=2):
        self.ids, self.document, self.revision = ids, document(revision), revision
        self.lease = AclSyncLease("tenant-a", "doc-a", "worker-a", 7, "later")
        self.calls, self.claimed, self.delivered, self.released = [], [event()], [], []
        self.lose_after_batch = False
        self.change_after_batch = False

    async def acquire_acl_sync_lease(self, **kwargs):
        self.calls.append("acquire")
        return self.lease

    async def renew_acl_sync_lease(self, **kwargs):
        self.calls.append("renew")
        return self.lease

    async def validate_acl_sync_lease(self, **kwargs):
        self.calls.append("validate")
        if self.lose_after_batch and self.calls.count("validate") >= 2:
            return None
        return self.revision

    async def release_acl_sync_lease(self, **kwargs):
        self.calls.append("release")
        return True

    async def get_document(self, tenant_id, doc_id):
        self.calls.append("get_document")
        return self.document

    async def get_chunk_manifest(self, tenant_id, doc_id, version_hash, index_version):
        self.calls.append("get_manifest")
        return self.ids

    async def claim_outbox(self, **kwargs):
        self.calls.append(("claim", kwargs["event_type"]))
        return self.claimed

    async def mark_outbox_delivered(self, **kwargs):
        self.calls.append("mark_delivered")
        self.delivered.append(kwargs["event_id"])
        return True

    async def release_outbox(self, **kwargs):
        self.calls.append("release_outbox")
        self.released.append(kwargs["event_id"])
        return True


class FakeVectorStore:
    def __init__(self, repository=None):
        self.calls, self.repository, self.fail = [], repository, False

    async def update_metadata(self, namespace, vector_id, metadata):
        self.calls.append((namespace, vector_id, metadata))
        if self.fail:
            raise RuntimeError("provider unavailable")
        if self.repository and self.repository.change_after_batch:
            self.repository.change_after_batch = False
            self.repository.revision += 1
            self.repository.document = replace(
                self.repository.document, acl_revision=self.repository.revision,
                allowed_users=("user-c",),
            )


@pytest.mark.asyncio
async def test_processor_uses_exact_manifest_and_latest_acl_under_distributed_lease():
    repository = FakeRepository()
    vectors = FakeVectorStore()
    processor = AclMetadataSyncProcessor(repository=repository, vector_store=vectors, batch_size=1)
    revision = await processor.process(event(), worker_id="worker-a")
    assert revision == 2
    assert [x[:2] for x in vectors.calls] == [("tenant-a", "chunk-1"), ("tenant-a", "chunk-2")]
    assert vectors.calls[0][2]["acl_revision"] == 2
    assert "renew" in repository.calls and repository.calls[-1] == "release"


@pytest.mark.asyncio
async def test_processor_stops_when_revision_changes_after_batch():
    repository = FakeRepository()
    repository.change_after_batch = True
    vectors = FakeVectorStore(repository)
    processor = AclMetadataSyncProcessor(repository=repository, vector_store=vectors, batch_size=1)
    with pytest.raises(RuntimeError, match="revision changed"):
        await processor.process(event(), worker_id="worker-a")
    assert len(vectors.calls) == 1


@pytest.mark.asyncio
async def test_processor_stops_on_lease_loss_after_batch():
    repository = FakeRepository()
    repository.lose_after_batch = True
    processor = AclMetadataSyncProcessor(repository=repository, vector_store=FakeVectorStore(), batch_size=1)
    with pytest.raises(RuntimeError, match="lease was lost"):
        await processor.process(event(), worker_id="worker-a")


@pytest.mark.asyncio
async def test_processor_fails_closed_for_missing_manifest_wrong_event_and_owner():
    processor = AclMetadataSyncProcessor(repository=FakeRepository(ids=None), vector_store=FakeVectorStore())
    with pytest.raises(ValueError, match="persisted chunk manifest"):
        await processor.process(event(), worker_id="worker-a")
    with pytest.raises(ValueError, match="event type"):
        await processor.process(replace(event(), event_type="document.ingest.requested"), worker_id="worker-a")
    with pytest.raises(PermissionError, match="leased by this worker"):
        await processor.process(event(owner="other"), worker_id="worker-a")


@pytest.mark.asyncio
async def test_processor_rejects_deleting_document():
    repository = FakeRepository()
    repository.document = replace(repository.document, status=IngestStatus.DELETING)
    processor = AclMetadataSyncProcessor(repository=repository, vector_store=FakeVectorStore())
    with pytest.raises(PermissionError, match="being deleted"):
        await processor.process(event(), worker_id="worker-a")


@pytest.mark.asyncio
async def test_outbox_consumer_claims_only_acl_events_and_marks_delivered_after_sync():
    repository = FakeRepository()
    processor = AclMetadataSyncProcessor(repository=repository, vector_store=FakeVectorStore())
    consumer = AclOutboxConsumer(repository=repository, processor=processor, worker_id="worker-a")
    result = await consumer.run_once(("tenant-a",))
    assert result.claimed == 1 and result.delivered == 1 and result.failed == 0
    assert ("claim", "document.acl.sync.requested") in repository.calls
    assert repository.calls.index("mark_delivered") > repository.calls.index("release")


@pytest.mark.asyncio
async def test_outbox_consumer_releases_event_when_vector_sync_fails():
    repository = FakeRepository()
    vectors = FakeVectorStore()
    vectors.fail = True
    processor = AclMetadataSyncProcessor(repository=repository, vector_store=vectors)
    consumer = AclOutboxConsumer(repository=repository, processor=processor, worker_id="worker-a")
    result = await consumer.run_once(("tenant-a",))
    assert result.failed == 1 and result.delivered == 0
    assert repository.released == ["outbox-a"]


def test_processor_rejects_unsafe_batch_and_concurrency():
    repository = FakeRepository()
    with pytest.raises(ValueError, match="batch_size"):
        AclMetadataSyncProcessor(repository=repository, vector_store=FakeVectorStore(), batch_size=101)
    with pytest.raises(ValueError, match="concurrency"):
        AclMetadataSyncProcessor(repository=repository, vector_store=FakeVectorStore(), concurrency=5)
