from dataclasses import replace

import pytest

from rag_contracts.events import IngestStatus, SourceType
from rag_contracts.ports.document_repository import DocumentSnapshot, OutboxRecord
from rag_ingest_worker.acl_metadata_sync import AclMetadataSyncProcessor


class FakeRepository:
    def __init__(self, document, manifest):
        self.document = document
        self.manifest = manifest
        self.reads = 0

    async def get_document(self, tenant_id, doc_id):
        self.reads += 1
        return self.document

    async def get_chunk_manifest(self, tenant_id, doc_id, version_hash, index_version):
        return self.manifest


class FakeVectorStore:
    def __init__(self, repository=None):
        self.calls = []
        self.repository = repository

    async def update_metadata(self, namespace, vector_id, metadata):
        self.calls.append((namespace, vector_id, metadata))


def document(revision=2):
    return DocumentSnapshot(
        tenant_id="tenant-a",
        doc_id="doc-a",
        owner_id="owner-a",
        filename="report.pdf",
        source_type=SourceType.PDF,
        object_key="tenant-a/doc-a/report.pdf",
        checksum_sha256="a" * 64,
        size_bytes=10,
        status=IngestStatus.INDEXED,
        event_id="event-a",
        visibility="group",
        allowed_users=("user-b",),
        allowed_groups=("finance",),
        classification="confidential",
        acl_revision=revision,
        doc_version_hash="a" * 64,
    )


def event(**overrides):
    payload = {
        "tenant_id": "tenant-a",
        "doc_id": "doc-a",
        "doc_version_hash": "a" * 64,
        "index_version": "v1",
        "acl_revision": 1,
        "tenant_acl_version": 3,
    }
    payload.update(overrides)
    return OutboxRecord(
        event_id="outbox-a",
        tenant_id="tenant-a",
        event_type="document.acl.sync.requested",
        payload=payload,
        created_at="2026-12-22T00:00:00Z",
        attempts=0,
    )


@pytest.mark.asyncio
async def test_sync_updates_only_manifest_ids_with_latest_acl_metadata():
    repository = FakeRepository(document(), ("chunk-1", "chunk-2"))
    vector_store = FakeVectorStore()
    processor = AclMetadataSyncProcessor(
        repository=repository, vector_store=vector_store, batch_size=1
    )

    revision = await processor.process(event())

    assert revision == 2
    assert [call[:2] for call in vector_store.calls] == [
        ("tenant-a", "chunk-1"),
        ("tenant-a", "chunk-2"),
    ]
    metadata = vector_store.calls[0][2]
    assert metadata["acl_revision"] == 2
    assert metadata["allowed_users"] == ["user-b"]
    assert metadata["allowed_groups"] == ["finance"]
    assert metadata["classification"] == "confidential"


@pytest.mark.asyncio
async def test_sync_fails_closed_when_manifest_is_missing():
    processor = AclMetadataSyncProcessor(
        repository=FakeRepository(document(), None),
        vector_store=FakeVectorStore(),
    )
    with pytest.raises(ValueError, match="persisted chunk manifest"):
        await processor.process(event())


@pytest.mark.asyncio
async def test_sync_rejects_duplicate_or_empty_manifest_ids():
    for manifest in (("chunk-1", "chunk-1"), ("chunk-1", "")):
        processor = AclMetadataSyncProcessor(
            repository=FakeRepository(document(), manifest),
            vector_store=FakeVectorStore(),
        )
        with pytest.raises(ValueError, match="empty or duplicate"):
            await processor.process(event())


@pytest.mark.asyncio
async def test_sync_rejects_wrong_event_type_and_tenant_mismatch():
    processor = AclMetadataSyncProcessor(
        repository=FakeRepository(document(), ("chunk-1",)),
        vector_store=FakeVectorStore(),
    )
    with pytest.raises(ValueError, match="event type"):
        await processor.process(replace(event(), event_type="document.deleted"))
    with pytest.raises(ValueError, match="tenant"):
        await processor.process(
            replace(event(), payload={**event().payload, "tenant_id": "tenant-b"})
        )


@pytest.mark.asyncio
async def test_sync_rejects_incomplete_event_identity():
    processor = AclMetadataSyncProcessor(
        repository=FakeRepository(document(), ("chunk-1",)),
        vector_store=FakeVectorStore(),
    )
    with pytest.raises(ValueError, match="index_version"):
        await processor.process(event(index_version=""))


@pytest.mark.asyncio
async def test_sync_retries_latest_acl_revision_when_it_changes_during_patch():
    class ChangingRepository(FakeRepository):
        async def get_document(self, tenant_id, doc_id):
            self.reads += 1
            if self.reads == 3:
                self.document = replace(self.document, acl_revision=3, allowed_users=("user-c",))
            return self.document

    repository = ChangingRepository(document(2), ("chunk-1",))
    vector_store = FakeVectorStore()
    processor = AclMetadataSyncProcessor(
        repository=repository,
        vector_store=vector_store,
        max_revision_refreshes=3,
    )

    revision = await processor.process(event())

    assert revision == 3
    assert len(vector_store.calls) == 2
    assert vector_store.calls[-1][2]["acl_revision"] == 3
    assert vector_store.calls[-1][2]["allowed_users"] == ["user-c"]


def test_sync_processor_rejects_unbounded_batch_and_concurrency():
    repository = FakeRepository(document(), ("chunk-1",))
    vector_store = FakeVectorStore()
    with pytest.raises(ValueError, match="batch_size"):
        AclMetadataSyncProcessor(
            repository=repository, vector_store=vector_store, batch_size=101
        )
    with pytest.raises(ValueError, match="concurrency"):
        AclMetadataSyncProcessor(
            repository=repository, vector_store=vector_store, concurrency=5
        )
