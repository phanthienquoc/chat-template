"""SQS-driven ingestion worker. Failed messages remain unacknowledged for redrive."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from rag_contracts.ports.interfaces import JobQueue
from rag_core.observability import configure_telemetry
from rag_ingest_worker.processor import RagIngestProcessor

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WorkerBatchResult:
    received: int
    succeeded: int
    failed: int


class IngestWorker:
    def __init__(self, *, queue: JobQueue, processor: RagIngestProcessor) -> None:
        configure_telemetry(service_name="rag-ingest-worker")
        self.tracer = trace.get_tracer("rag-ingest-worker")
        self.queue = queue
        self.processor = processor

    async def run_once(self, *, max_messages: int = 5) -> WorkerBatchResult:
        jobs = await self.queue.receive(max_messages=max_messages)
        succeeded = 0
        failed = 0
        for job in jobs:
            try:
                with self.tracer.start_as_current_span(
                    "ingest.process",
                    kind=SpanKind.CONSUMER,
                    attributes={
                        "messaging.system": "aws_sqs",
                        "messaging.operation.name": "process",
                        "messaging.message.id": job.event_id,
                        "rag.ingest.source_type": job.source_type.value,
                    },
                    record_exception=False,
                    set_status_on_exception=False,
                ) as span:
                    try:
                        result = await self.processor.process(job)
                        await self.queue.acknowledge(job.event_id)
                        span.set_attribute("rag.ingest.outcome", "success")
                    except Exception as exc:
                        span.set_attribute("error.type", type(exc).__name__)
                        span.set_status(Status(StatusCode.ERROR))
                        raise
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
