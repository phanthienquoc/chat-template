"""SQS ingestion worker with atomic completion and exact prior-version cleanup."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from rag_contracts.events import IngestJob
from rag_contracts.ports.document_repository import DocumentRepository
from rag_contracts.ports.interfaces import JobQueue, VectorStore
from opentelemetry import trace

from rag_core.sqs_tracing import sqs_consumer_span
from rag_ingest_worker.processor import IngestResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WorkerBatchResult:
    received: int
    succeeded: int
    failed: int


class IngestProcessor(Protocol):
    vector_store: VectorStore

    async def process(self, job: IngestJob) -> IngestResult: ...


class IngestWorker:
    def __init__(self, *, queue: JobQueue, processor: IngestProcessor,
                 repository: DocumentRepository) -> None:
        self.queue = queue
        self.processor = processor
        self.vector_store = processor.vector_store
        self.repository = repository

    async def _complete_and_cleanup(self, job: IngestJob, result: IngestResult) -> None:
        manifest = result.manifest
        if not job.doc_version_hash or not job.index_version:
            raise ValueError("legacy ingest event is missing immutable version identity")
        expected = (job.tenant_id, job.doc_id, job.doc_version_hash, job.index_version)
        if (manifest.repository_key != expected or result.tenant_id != job.tenant_id
                or result.doc_id != job.doc_id or result.index_version != job.index_version
                or result.chunk_ids != manifest.chunk_ids):
            raise ValueError("ingest result manifest identity does not match trusted job")

        completed = await self.repository.complete_ingest(
            job.tenant_id, job.doc_id, job.event_id, job.doc_version_hash,
            job.index_version, manifest.chunk_ids,
        )
        persisted = completed.manifest
        if (
            (persisted.tenant_id, persisted.doc_id, persisted.doc_version_hash,
             persisted.index_version) != expected
            or persisted.chunk_ids != manifest.chunk_ids
        ):
            raise ValueError("repository completion returned a conflicting manifest")

        # DB completion is atomic and durable. External vector cleanup stays outside
        # that transaction; an unacked replay re-lists manifests and retries deletes.
        records = await self.repository.list_chunk_manifests(job.tenant_id, job.doc_id)
        stale_ids: set[str] = set()
        for record in records:
            if record.tenant_id != job.tenant_id or record.doc_id != job.doc_id:
                raise ValueError("repository returned a cross-tenant/document manifest")
            if record.index_version == job.index_version and record.doc_version_hash != job.doc_version_hash:
                stale_ids.update(set(record.chunk_ids) - set(manifest.chunk_ids))
        if stale_ids:
            await self.vector_store.delete(job.tenant_id, tuple(sorted(stale_ids)))

    async def run_once(self, *, max_messages: int = 5) -> WorkerBatchResult:
        jobs = await self.queue.receive(max_messages=max_messages)
        succeeded = failed = 0
        for job in jobs:
            try:
                with sqs_consumer_span(
                    trace.get_tracer(__name__),
                    event_id=job.event_id,
                    source_type=job.source_type.value,
                ):
                    result = await self.processor.process(job)
                    await self._complete_and_cleanup(job, result)
                    await self.queue.acknowledge(job.event_id)
                succeeded += 1
                logger.info("Ingest event completed: event_id=%s doc_id=%s chunks=%d",
                            job.event_id, result.doc_id, len(result.chunk_ids))
            except Exception as exc:
                failed += 1
                logger.error("Ingest event failed and will be retried by SQS: event_id=%s error=%s",
                             job.event_id, type(exc).__name__)
        return WorkerBatchResult(received=len(jobs), succeeded=succeeded, failed=failed)

    async def run_forever(self, *, max_messages: int = 5) -> None:
        while True:
            try:
                await self.run_once(max_messages=max_messages)
            except Exception as exc:
                logger.error("SQS polling failed (%s); retrying", type(exc).__name__)
                await asyncio.sleep(5)
