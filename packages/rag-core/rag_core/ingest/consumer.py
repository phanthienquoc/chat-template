from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from rag_contracts.events import IngestJob, IngestStatus
from rag_contracts.ports.interfaces import JobQueue

from rag_core.ingest.state_machine import IngestStateStore


@dataclass(frozen=True, slots=True)
class IngestBatchResult:
    received: int = 0
    processed: int = 0
    retried: int = 0
    dead_lettered: int = 0
    duplicates: int = 0


@dataclass(frozen=True, slots=True)
class IngestJobContext:
    idempotency_key: str
    state_store: IngestStateStore

    async def transition(self, status: IngestStatus) -> None:
        await self.state_store.transition(self.idempotency_key, status)


IngestHandler = Callable[[IngestJob, IngestJobContext], Awaitable[None]]


class IngestConsumer:
    def __init__(
        self,
        source_queue: JobQueue,
        retry_queue: JobQueue,
        dead_letter_queue: JobQueue,
        state_store: IngestStateStore,
        handler: IngestHandler,
        *,
        max_attempts: int = 3,
        batch_size: int = 10,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        self.source_queue = source_queue
        self.retry_queue = retry_queue
        self.dead_letter_queue = dead_letter_queue
        self.state_store = state_store
        self.handler = handler
        self.max_attempts = max_attempts
        self.batch_size = batch_size

    async def run_once(self) -> IngestBatchResult:
        jobs = await self.source_queue.receive(max_messages=self.batch_size)
        processed = retried = dead_lettered = duplicates = 0
        for job in jobs:
            outcome = await self._process(job)
            if outcome == "processed":
                processed += 1
            elif outcome == "retried":
                retried += 1
            elif outcome == "dead_lettered":
                dead_lettered += 1
            else:
                duplicates += 1
        return IngestBatchResult(
            received=len(jobs),
            processed=processed,
            retried=retried,
            dead_lettered=dead_lettered,
            duplicates=duplicates,
        )

    async def _process(self, job: IngestJob) -> str:
        claimed = await self.state_store.claim(job.idempotency_key, job.attempt)
        if not claimed:
            await self.source_queue.acknowledge(job.event_id)
            return "duplicate"

        try:
            await self.state_store.transition(job.idempotency_key, IngestStatus.PARSING)
            context = IngestJobContext(job.idempotency_key, self.state_store)
            await self.handler(job, context)
            await self.state_store.transition(job.idempotency_key, IngestStatus.INDEXED)
            await self.state_store.complete(job.idempotency_key)
            await self.source_queue.acknowledge(job.event_id)
            return "processed"
        except Exception as error:
            try:
                await self._handle_failure(job, error)
            except Exception:
                await self.state_store.release(job.idempotency_key)
                raise
            return "retried" if job.attempt < self.max_attempts else "dead_lettered"

    async def _handle_failure(self, job: IngestJob, error: Exception) -> None:
        message = f"{type(error).__name__}: {error}"[:1000]
        if job.attempt < self.max_attempts:
            await self.state_store.transition(
                job.idempotency_key, IngestStatus.RETRY_SCHEDULED, error=message
            )
            retry_job = job.model_copy(
                update={
                    "event_id": f"{job.event_id}:retry:{job.attempt + 1}",
                    "attempt": job.attempt + 1,
                }
            )
            await self.retry_queue.publish(retry_job)
            await self.state_store.schedule_retry(job.idempotency_key, job.attempt + 1)
        else:
            await self.state_store.transition(
                job.idempotency_key, IngestStatus.FAILED, error=message
            )
            await self.dead_letter_queue.publish(job)
            await self.state_store.complete(job.idempotency_key)
        await self.source_queue.acknowledge(job.event_id)
