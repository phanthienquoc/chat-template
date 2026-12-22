import pytest

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.ports.document_repository import ChunkManifestRecord, IngestCompletionResult
from rag_ingest_worker.manifest import ChunkManifest
from rag_ingest_worker.worker import IngestWorker


def job():
    return IngestJob(
        event_id="evt-1", idempotency_key="t1:d1:hash-new:v1",
        tenant_id="t1", doc_id="d1", source_type=SourceType.PDF,
        s3_uri="s3://bucket/t1/d1/a.pdf", schema_version="v1", acl_version=0,
        doc_version_hash="hash-new", index_version="v1",
    )


def manifest(ids=("new-a", "new-b"), version="hash-new", index="v1"):
    return ChunkManifest("t1", "d1", version, index, tuple(sorted(ids)))


def old(version, index, ids):
    return ChunkManifestRecord("t1", "d1", version, index, tuple(ids))


class StubQueue:
    def __init__(self):
        self.jobs, self.acked, self.events = [job()], [], []
    async def receive(self, *, max_messages=10):
        return self.jobs[:max_messages]
    async def acknowledge(self, event_id):
        self.events.append("ack")
        self.acked.append(event_id)


class StubVectorStore:
    def __init__(self, events):
        self.events, self.deleted, self.fail_once = events, [], False
    async def delete(self, namespace, ids):
        self.events.append("delete")
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError("vector store unavailable")
        self.deleted.append((namespace, tuple(ids)))


class SuccessProcessor:
    def __init__(self, events, value=None):
        self.events, self.vector_store = events, StubVectorStore(events)
        self.value = value or manifest()
    async def process(self, item):
        self.events.append("upsert")
        return type("Result", (), {
            "tenant_id": item.tenant_id, "doc_id": item.doc_id,
            "index_version": item.index_version, "chunk_ids": self.value.chunk_ids,
            "manifest": self.value,
        })()


class StubRepository:
    def __init__(self, events, prior=()):
        self.events, self.records = events, list(prior)
        self.complete_calls, self.fail_complete = [], False
    async def complete_ingest(self, tenant_id, doc_id, event_id, doc_version_hash, index_version, chunk_ids):
        self.events.append("complete_ingest")
        self.complete_calls.append((tenant_id, doc_id, event_id, doc_version_hash, index_version, tuple(chunk_ids)))
        if self.fail_complete:
            raise RuntimeError("database unavailable")
        record = ChunkManifestRecord(tenant_id, doc_id, doc_version_hash, index_version, tuple(chunk_ids))
        existing = next((x for x in self.records if
                         (x.doc_version_hash, x.index_version) == (doc_version_hash, index_version)), None)
        if existing is not None and existing != record:
            raise ValueError("conflicting replay")
        if existing is None:
            self.records.append(record)
        return IngestCompletionResult(manifest=record, already_completed=existing is not None)
    async def list_chunk_manifests(self, tenant_id, doc_id):
        self.events.append("list_manifests")
        return tuple(self.records)


@pytest.mark.asyncio
async def test_atomic_completion_same_index_cleanup_then_ack_preserves_old_indexes():
    events, queue = [], StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events, prior=(
        old("hash-old", "v1", ("old-a", "old-b")),
        old("hash-rollback", "v0", ("rollback-a",)),
    ))
    result = await IngestWorker(queue=queue, processor=processor, repository=repository).run_once()
    assert result.succeeded == 1
    assert repository.complete_calls == [("t1", "d1", "evt-1", "hash-new", "v1", ("new-a", "new-b"))]
    assert processor.vector_store.deleted == [("t1", ("old-a", "old-b"))]
    assert events.index("complete_ingest") < events.index("list_manifests") < events.index("delete") < events.index("ack")
    assert queue.acked == ["evt-1"]


@pytest.mark.asyncio
async def test_worker_excludes_current_ids_and_retains_other_index_versions():
    events, queue = [], StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events, prior=(
        old("hash-old", "v1", ("new-a", "old-a")),
        old("hash-old", "v0", ("rollback-a",)),
    ))
    result = await IngestWorker(queue=queue, processor=processor, repository=repository).run_once()
    assert result.succeeded == 1
    assert processor.vector_store.deleted == [("t1", ("old-a",))]
    assert old("hash-old", "v0", ("rollback-a",)) in repository.records


@pytest.mark.asyncio
async def test_cleanup_failure_replays_atomic_completion_and_retries_before_ack():
    events, queue = [], StubQueue()
    processor = SuccessProcessor(events)
    processor.vector_store.fail_once = True
    repository = StubRepository(events, prior=(old("hash-old", "v1", ("old-a",)),))
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)
    first = await worker.run_once()
    assert first.failed == 1 and queue.acked == []
    second = await worker.run_once()
    assert second.succeeded == 1 and queue.acked == ["evt-1"]
    assert len(repository.complete_calls) == 2
    assert processor.vector_store.deleted == [("t1", ("old-a",))]


@pytest.mark.asyncio
async def test_completion_failure_does_not_list_or_ack():
    events, queue = [], StubQueue()
    processor, repository = SuccessProcessor(events), StubRepository(events)
    repository.fail_complete = True
    result = await IngestWorker(queue=queue, processor=processor, repository=repository).run_once()
    assert result.failed == 1 and queue.acked == []
    assert "list_manifests" not in events


@pytest.mark.asyncio
async def test_worker_fails_closed_for_legacy_event_without_explicit_identity():
    events, queue = [], StubQueue()
    queue.jobs = [job().model_copy(update={"doc_version_hash": None})]
    processor, repository = SuccessProcessor(events), StubRepository(events)
    result = await IngestWorker(queue=queue, processor=processor, repository=repository).run_once()
    assert result.failed == 1 and queue.acked == []
    assert repository.complete_calls == []


@pytest.mark.asyncio
async def test_worker_fails_closed_for_manifest_identity_mismatch():
    events, queue = [], StubQueue()
    processor = SuccessProcessor(events, manifest(version="other-version"))
    repository = StubRepository(events)
    result = await IngestWorker(queue=queue, processor=processor, repository=repository).run_once()
    assert result.failed == 1 and queue.acked == []
    assert repository.complete_calls == []


@pytest.mark.asyncio
async def test_worker_fails_closed_for_cross_tenant_repository_record():
    events, queue = [], StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events, prior=(
        ChunkManifestRecord("tenant-other", "d1", "old", "v1", ("foreign-id",)),
    ))
    result = await IngestWorker(queue=queue, processor=processor, repository=repository).run_once()
    assert result.failed == 1 and queue.acked == []
    assert processor.vector_store.deleted == []
