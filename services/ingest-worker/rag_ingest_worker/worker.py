"""SQS-driven ingestion worker. Failed messages remain unacknowledged for redrive."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from rag_contracts.ports.interfaces import JobQueue
from rag_ingest_worker.processor import RagIngestProcessor

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WorkerBatchResult:
    received: int
    succeeded: int
    failed: int


class IngestWorker:
    def __init__(self, *, queue: JobQueue, processor: RagIngestProcessor) -> None:
        self.queue = queue
        self.processor = processor

    async def run_once(self, *, max_messages: int = 5) -> WorkerBatchResult:
        jobs = await self.queue.receive(max_messages=max_messages)
        succeeded = 0
        failed = 0
        for job in jobs:
            try:
                result = await self.processor.process(job)
                await self.queue.acknowledge(job.event_id)
                succeeded += 1
                logger.info(
                    "Ingest event completed: event_id=%s doc_id=%s chunks=%d",
                    job.event_id,
                    result.doc_id,
                    len(result.chunk_ids),
                )
            except Exception as exc:
                failed += 1
                # Do not acknowledge: SQS visibility timeout and redrive policy
                # control retries and eventual DLQ routing.
                logger.error(
                    "Ingest event failed and will be retried by SQS: event_id=%s error=%s",
                    job.event_id,
                    type(exc).__name__,
                )
        return WorkerBatchResult(received=len(jobs), succeeded=succeeded, failed=failed)

    async def run_forever(self, *, max_messages: int = 5) -> None:
        while True:
            try:
                await self.run_once(max_messages=max_messages)
            except Exception as exc:
                logger.error("SQS polling failed (%s); retrying", type(exc).__name__)
                await asyncio.sleep(5)
