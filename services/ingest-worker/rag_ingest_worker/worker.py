"""SQS ingestion worker with durable manifest-before-ack semantics."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from rag_contracts.events import IngestJob, IngestStatus
from rag_contracts.ports.document_repository import DocumentRepository
from rag_contracts.ports.interfaces import JobQueue, VectorStore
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
    def __init__(
        self,
        *,
        queue: JobQueue,
        processor: IngestProcessor,
        repository: DocumentRepository,
    ) -> None:
        self.queue = queue
        self.processor = processor
        self.vector_store = processor.vector_store
        self.repository = repository

    async def _persist_manifest_and_index(self, job: IngestJob, result: IngestResult) -> None:
        manifest = result.manifest
        if (
            manifest.tenant_id != job.tenant_id
            or manifest.doc_id != job.doc_id
            or result.tenant_id != job.tenant_id
            or result.doc_id != job.doc_id
            or result.index_version != manifest.index_version
        ):
            raise ValueError("ingest result manifest identity does not match trusted job")

        tenant_id, doc_id, version_hash, index_version = manifest.repository_key
        status = await self.repository.get_status(tenant_id, doc_id)
        if status in {IngestStatus.DELETING, IngestStatus.DELETED}:
            raise PermissionError("document is being deleted; ingestion cannot be indexed")
        previous_ids = await self.repository.get_chunk_manifest(
            tenant_id, doc_id, version_hash, index_version
        )
        stale_ids = tuple(sorted(set(previous_ids or ()) - set(manifest.chunk_ids)))
        if stale_ids:
            # Delete only exact IDs read from the durable prior manifest. This is
            # idempotent and happens before replacing that manifest so a failed
            # persistence attempt can safely retry with the same prior ID set.
            await self.vector_store.delete(tenant_id, stale_ids)

        await self.repository.put_chunk_manifest(
            tenant_id,
            doc_id,
            version_hash,
            index_version,
            manifest.chunk_ids,
        )

        if status is IngestStatus.INDEXED:
            return
        if status in {IngestStatus.DELETING, IngestStatus.DELETED}:
            raise PermissionError("document is being deleted; ingestion cannot be indexed")
        changed = await self.repository.transition_status(
            tenant_id=tenant_id,
            doc_id=doc_id,
            expected=(status,),
            target=IngestStatus.INDEXED,
        )
        if not changed:
            current = await self.repository.get_status(tenant_id, doc_id)
            if current is not IngestStatus.INDEXED:
                raise RuntimeError("document status changed before manifest indexing completed")

    async def run_once(self, *, max_messages: int = 5) -> WorkerBatchResult:
        jobs = await self.queue.receive(max_messages=max_messages)
        succeeded = 0
        failed = 0
        for job in jobs:
            try:
                result = await self.processor.process(job)
                await self._persist_manifest_and_index(job, result)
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
