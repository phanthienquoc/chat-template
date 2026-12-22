import pytest

from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_ingest_worker.manifest import ChunkManifest
from rag_ingest_worker.worker import IngestWorker


def job():
    return IngestJob(
        event_id="evt-1", idempotency_key="t1:d1:hash:v1",
        tenant_id="t1", doc_id="d1", source_type=SourceType.PDF,
        s3_uri="s3://bucket/t1/d1/a.pdf", schema_version="v1", acl_version=0,
    )


def manifest(ids=("one", "two"), *, tenant="t1", doc="d1"):
    return ChunkManifest(
        tenant_id=tenant,
        doc_id=doc,
        doc_version_hash="hash",
        index_version="v1",
        chunk_ids=tuple(sorted(ids)),
    )


class StubQueue:
    def __init__(self):
        self.jobs = [job()]
        self.acked = []
        self.events = []

    async def receive(self, *, max_messages=10):
        return self.jobs[:max_messages]

    async def acknowledge(self, event_id):
        self.events.append("ack")
        self.acked.append(event_id)


class StubVectorStore:
    def __init__(self, events):
        self.events = events
        self.deleted = []

    async def delete(self, namespace, ids):
        self.events.append("delete")
        self.deleted.append((namespace, tuple(ids)))


class SuccessProcessor:
    def __init__(self, events, *, result_manifest=None):
        self.events = events
        self.vector_store = StubVectorStore(events)
        self.result_manifest = result_manifest or manifest()

    async def process(self, item):
        self.events.append("upsert")
        return type(
            "Result",
            (),
            {
                "tenant_id": item.tenant_id,
                "doc_id": item.doc_id,
                "index_version": self.result_manifest.index_version,
                "chunk_ids": self.result_manifest.chunk_ids,
                "manifest": self.result_manifest,
            },
        )()


class FailureProcessor:
    def __init__(self):
        self.vector_store = StubVectorStore([])

    async def process(self, item):
        raise RuntimeError("provider unavailable")


class StubRepository:
    def __init__(self, events, *, previous=None, status=IngestStatus.EMBEDDING):
        self.events = events
        self.previous = previous
        self.status = status
        self.manifests = []
        self.fail_put = False
        self.transitioned = []

    async def get_chunk_manifest(self, tenant_id, doc_id, version_hash, index_version):
        self.events.append("read_manifest")
        return self.previous

    async def put_chunk_manifest(self, tenant_id, doc_id, version_hash, index_version, ids):
        self.events.append("put_manifest")
        if self.fail_put:
            raise RuntimeError("database unavailable")
        self.manifests.append((tenant_id, doc_id, version_hash, index_version, tuple(ids)))

    async def get_status(self, tenant_id, doc_id):
        self.events.append("get_status")
        return self.status

    async def transition_status(self, *, tenant_id, doc_id, expected, target):
        self.events.append("index")
        self.transitioned.append((tenant_id, doc_id, expected, target))
        if self.status not in expected:
            return False
        self.status = target
        return True


@pytest.mark.asyncio
async def test_worker_persists_manifest_before_index_and_ack():
    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events)
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.succeeded == 1
    assert repository.manifests == [("t1", "d1", "hash", "v1", ("one", "two"))]
    assert repository.status is IngestStatus.INDEXED
    assert events.index("put_manifest") < events.index("index") < events.index("ack")
    assert queue.acked == ["evt-1"]


@pytest.mark.asyncio
async def test_worker_deletes_only_stale_ids_from_prior_exact_manifest_before_replace():
    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events, previous=("one", "old-a", "old-b"))
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.succeeded == 1
    assert processor.vector_store.deleted == [("t1", ("old-a", "old-b"))]
    assert events.index("delete") < events.index("put_manifest") < events.index("ack")


@pytest.mark.asyncio
async def test_worker_does_not_ack_when_manifest_persistence_fails():
    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events)
    repository.fail_put = True
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.failed == 1
    assert queue.acked == []
    assert repository.status is IngestStatus.EMBEDDING


@pytest.mark.asyncio
async def test_worker_rejects_manifest_from_another_tenant_or_document():
    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events, result_manifest=manifest(tenant="tenant-b"))
    repository = StubRepository(events)
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.failed == 1
    assert queue.acked == []
    assert repository.manifests == []


@pytest.mark.asyncio
async def test_worker_does_not_mark_deleting_document_indexed_or_acknowledge():
    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events)
    repository = StubRepository(events, status=IngestStatus.DELETING)
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.failed == 1
    assert repository.manifests == []
    assert repository.status is IngestStatus.DELETING
    assert queue.acked == []


@pytest.mark.asyncio
async def test_worker_leaves_processor_failure_for_sqs_redrive():
    events = []
    queue = StubQueue()
    repository = StubRepository(events)
    worker = IngestWorker(queue=queue, processor=FailureProcessor(), repository=repository)

    result = await worker.run_once()

    assert result.failed == 1
    assert queue.acked == []
    assert repository.manifests == []



@pytest.mark.asyncio
async def test_worker_does_not_ack_if_document_enters_deleting_during_index_cas():
    class RacingRepository(StubRepository):
        async def transition_status(self, *, tenant_id, doc_id, expected, target):
            self.events.append("index")
            self.status = IngestStatus.DELETING
            return False

    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events)
    repository = RacingRepository(events)
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.failed == 1
    assert repository.manifests
    assert repository.status is IngestStatus.DELETING
    assert queue.acked == []


@pytest.mark.asyncio
async def test_worker_keeps_prior_manifest_when_exact_stale_vector_delete_fails():
    class FailingDeleteVectorStore(StubVectorStore):
        async def delete(self, namespace, ids):
            self.events.append("delete")
            raise RuntimeError("vector store unavailable")

    events = []
    queue = StubQueue()
    processor = SuccessProcessor(events)
    processor.vector_store = FailingDeleteVectorStore(events)
    repository = StubRepository(events, previous=("one", "old-stale"))
    worker = IngestWorker(queue=queue, processor=processor, repository=repository)

    result = await worker.run_once()

    assert result.failed == 1
    assert repository.manifests == []
    assert queue.acked == []
