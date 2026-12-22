import pytest
from opentelemetry import trace

from rag_contracts.events import IngestJob, SourceType
from rag_ingest_worker.worker import IngestWorker


def job():
    return IngestJob(
        event_id="evt-1", idempotency_key="t1:d1:hash:v1",
        tenant_id="t1", doc_id="d1", source_type=SourceType.PDF,
        s3_uri="s3://bucket/t1/d1/a.pdf", schema_version="v1", acl_version=0,
    )


class StubQueue:
    def __init__(self):
        self.jobs = [job()]
        self.acked = []

    async def receive(self, *, max_messages=10):
        return self.jobs[:max_messages]

    async def acknowledge(self, event_id):
        self.acked.append(event_id)


class SuccessProcessor:
    async def process(self, item):
        return type("Result", (), {"doc_id": item.doc_id, "chunk_ids": ("one", "two")})()


class FailureProcessor:
    async def process(self, item):
        raise RuntimeError("provider unavailable")


@pytest.mark.asyncio
async def test_worker_acknowledges_only_successful_ingestion():
    queue = StubQueue()
    worker = IngestWorker(queue=queue, processor=SuccessProcessor())
    result = await worker.run_once()
    assert result.received == 1
    assert result.succeeded == 1
    assert result.failed == 0
    assert queue.acked == ["evt-1"]


@pytest.mark.asyncio
async def test_worker_leaves_failed_message_for_sqs_redrive():
    queue = StubQueue()
    worker = IngestWorker(queue=queue, processor=FailureProcessor())
    result = await worker.run_once()
    assert result.failed == 1
    assert queue.acked == []


@pytest.mark.asyncio
async def test_worker_runs_processor_inside_consumer_span():
    class TracingProcessor:
        async def process(self, item):
            span_context = trace.get_current_span().get_span_context()
            assert span_context.is_valid
            assert span_context.trace_id != 0
            return type("Result", (), {"doc_id": item.doc_id, "chunk_ids": ("one",)})()

    queue = StubQueue()
    worker = IngestWorker(queue=queue, processor=TracingProcessor())
    result = await worker.run_once()

    assert result.succeeded == 1
    assert queue.acked == ["evt-1"]
