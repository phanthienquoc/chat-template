from __future__ import annotations

import pytest

from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_core.ingest.consumer import IngestConsumer, IngestJobContext
from rag_core.ingest.state_machine import (
    InMemoryIngestStateStore,
    IngestStateMachine,
    InvalidIngestTransition,
)


class FakeQueue:
    def __init__(self, jobs: list[IngestJob] | None = None) -> None:
        self.jobs = list(jobs or [])
        self.acknowledged: list[str] = []
        self.published: list[IngestJob] = []
        self.publish_error: Exception | None = None

    async def publish(self, job: IngestJob) -> None:
        if self.publish_error is not None:
            raise self.publish_error
        self.published.append(job)

    async def receive(self, *, max_messages: int = 10) -> list[IngestJob]:
        batch = self.jobs[:max_messages]
        self.jobs = self.jobs[max_messages:]
        return batch

    async def acknowledge(self, event_id: str) -> None:
        self.acknowledged.append(event_id)


def make_job(*, event_id: str = "event-1", attempt: int = 1) -> IngestJob:
    return IngestJob(
        event_id=event_id,
        idempotency_key="tenant-1:doc-1:checksum:pipeline-v1",
        tenant_id="tenant-1",
        doc_id="doc-1",
        source_type=SourceType.PDF,
        s3_uri="s3://raw/tenant-1/doc-1.pdf",
        schema_version="1",
        acl_version=0,
        attempt=attempt,
    )


@pytest.mark.parametrize(
    "current,target",
    [
        (IngestStatus.QUEUED, IngestStatus.PARSING),
        (IngestStatus.PARSING, IngestStatus.CHUNKING),
        (IngestStatus.CHUNKING, IngestStatus.EMBEDDING),
        (IngestStatus.EMBEDDING, IngestStatus.INDEXED),
        (IngestStatus.PARSING, IngestStatus.RETRY_SCHEDULED),
        (IngestStatus.CHUNKING, IngestStatus.FAILED),
    ],
)
def test_state_machine_accepts_valid_transitions(
    current: IngestStatus, target: IngestStatus
) -> None:
    IngestStateMachine.validate(current, target)


def test_state_machine_rejects_invalid_transition() -> None:
    with pytest.raises(InvalidIngestTransition):
        IngestStateMachine.validate(IngestStatus.INDEXED, IngestStatus.PARSING)


@pytest.mark.asyncio
async def test_consumer_processes_job_and_marks_it_indexed() -> None:
    job = make_job()
    source = FakeQueue([job])
    retry = FakeQueue()
    dead_letter = FakeQueue()
    state = InMemoryIngestStateStore()

    async def handler(received: IngestJob, context: IngestJobContext) -> None:
        assert received == job
        await context.transition(IngestStatus.CHUNKING)
        await context.transition(IngestStatus.EMBEDDING)

    consumer = IngestConsumer(source, retry, dead_letter, state, handler)
    result = await consumer.run_once()

    assert result.received == 1
    assert result.processed == 1
    assert source.acknowledged == [job.event_id]
    assert state.statuses[job.idempotency_key] is IngestStatus.INDEXED
    assert not retry.published
    assert not dead_letter.published


@pytest.mark.asyncio
async def test_consumer_schedules_retry_with_incremented_attempt() -> None:
    job = make_job()
    source = FakeQueue([job])
    retry = FakeQueue()
    dead_letter = FakeQueue()
    state = InMemoryIngestStateStore()

    async def handler(received: IngestJob, context: IngestJobContext) -> None:
        raise TimeoutError("provider timed out")

    consumer = IngestConsumer(source, retry, dead_letter, state, handler)
    result = await consumer.run_once()

    assert result.retried == 1
    assert retry.published[0].attempt == 2
    assert retry.published[0].idempotency_key == job.idempotency_key
    assert retry.published[0].event_id == "event-1:retry:2"
    assert source.acknowledged == [job.event_id]
    assert state.statuses[job.idempotency_key] is IngestStatus.RETRY_SCHEDULED
    assert state.highest_attempts[job.idempotency_key] == 2


@pytest.mark.asyncio
async def test_consumer_sends_exhausted_job_to_dead_letter_queue() -> None:
    job = make_job(attempt=3)
    source = FakeQueue([job])
    retry = FakeQueue()
    dead_letter = FakeQueue()
    state = InMemoryIngestStateStore()

    async def handler(received: IngestJob, context: IngestJobContext) -> None:
        raise ValueError("invalid PDF")

    consumer = IngestConsumer(
        source, retry, dead_letter, state, handler, max_attempts=3
    )
    result = await consumer.run_once()

    assert result.dead_lettered == 1
    assert dead_letter.published == [job]
    assert source.acknowledged == [job.event_id]
    assert state.statuses[job.idempotency_key] is IngestStatus.FAILED


@pytest.mark.asyncio
async def test_consumer_acknowledges_duplicate_delivery_without_processing() -> None:
    job = make_job()
    source = FakeQueue([job, job])
    retry = FakeQueue()
    dead_letter = FakeQueue()
    state = InMemoryIngestStateStore()
    calls = 0

    async def handler(received: IngestJob, context: IngestJobContext) -> None:
        nonlocal calls
        calls += 1
        await context.transition(IngestStatus.CHUNKING)
        await context.transition(IngestStatus.EMBEDDING)

    consumer = IngestConsumer(source, retry, dead_letter, state, handler)
    result = await consumer.run_once()

    assert result.processed == 1
    assert result.duplicates == 1
    assert calls == 1
    assert source.acknowledged == [job.event_id, job.event_id]


@pytest.mark.asyncio
async def test_consumer_does_not_acknowledge_when_retry_publish_fails() -> None:
    job = make_job()
    source = FakeQueue([job])
    retry = FakeQueue()
    dead_letter = FakeQueue()
    state = InMemoryIngestStateStore()

    retry.publish_error = ConnectionError("retry queue unavailable")

    async def handler(received: IngestJob, context: IngestJobContext) -> None:
        raise TimeoutError("temporary failure")

    consumer = IngestConsumer(source, retry, dead_letter, state, handler)
    with pytest.raises(ConnectionError):
        await consumer.run_once()

    assert source.acknowledged == []
    assert job.idempotency_key not in state._active



@pytest.mark.asyncio
async def test_state_store_rejects_stale_attempt_after_retry_is_scheduled() -> None:
    job = make_job()
    state = InMemoryIngestStateStore()
    assert await state.claim(job.idempotency_key, 1)
    await state.transition(job.idempotency_key, IngestStatus.PARSING)
    await state.transition(job.idempotency_key, IngestStatus.RETRY_SCHEDULED)
    await state.schedule_retry(job.idempotency_key, 2)

    assert not await state.claim(job.idempotency_key, 1)
    assert await state.claim(job.idempotency_key, 2)
    await state.release(job.idempotency_key)


@pytest.mark.asyncio
async def test_consumer_does_not_acknowledge_when_dead_letter_publish_fails() -> None:
    job = make_job(attempt=3)
    source = FakeQueue([job])
    retry = FakeQueue()
    dead_letter = FakeQueue()
    dead_letter.publish_error = ConnectionError("dead-letter queue unavailable")
    state = InMemoryIngestStateStore()

    async def handler(received: IngestJob, context: IngestJobContext) -> None:
        raise ValueError("invalid PDF")

    consumer = IngestConsumer(
        source, retry, dead_letter, state, handler, max_attempts=3
    )
    with pytest.raises(ConnectionError):
        await consumer.run_once()

    assert source.acknowledged == []
    assert state.statuses[job.idempotency_key] is IngestStatus.PARSING
    assert job.idempotency_key not in state._active
