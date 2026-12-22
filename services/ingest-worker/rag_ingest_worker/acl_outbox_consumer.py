"""Tenant-scoped outbox consumer for ACL metadata synchronization."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol, Sequence

from rag_contracts.ports.document_repository import DocumentRepository
from rag_ingest_worker.acl_metadata_sync import AclMetadataSyncProcessor

logger = logging.getLogger(__name__)
ACL_SYNC_EVENT = "document.acl.sync.requested"


class TenantIdSource(Protocol):
    """Trusted scheduler-provided tenant IDs; never derived from outbox payloads."""
    async def tenant_ids(self) -> Sequence[str]: ...


@dataclass(frozen=True, slots=True)
class AclOutboxBatchResult:
    claimed: int
    delivered: int
    failed: int


class AclOutboxConsumer:
    def __init__(self, *, repository: DocumentRepository, processor: AclMetadataSyncProcessor,
                 worker_id: str, batch_size: int = 25, lease_seconds: int = 60) -> None:
        if not worker_id:
            raise ValueError("worker_id is required")
        if not 1 <= batch_size <= 100:
            raise ValueError("batch_size must be between 1 and 100")
        self.repository = repository
        self.processor = processor
        self.worker_id = worker_id
        self.batch_size = batch_size
        self.lease_seconds = lease_seconds

    async def run_once(self, tenant_ids: Sequence[str]) -> AclOutboxBatchResult:
        normalized = tuple(dict.fromkeys(tenant_ids))
        if any(not tenant_id or not tenant_id.strip() for tenant_id in normalized):
            raise ValueError("tenant IDs must be non-empty trusted scheduler values")
        claimed = delivered = failed = 0
        for tenant_id in normalized:
            records = await self.repository.claim_outbox(
                tenant_id=tenant_id, event_type=ACL_SYNC_EVENT, worker_id=self.worker_id,
                limit=self.batch_size, lease_seconds=self.lease_seconds,
            )
            claimed += len(records)
            for record in records:
                try:
                    if record.tenant_id != tenant_id or record.lease_owner != self.worker_id:
                        raise PermissionError("claimed outbox record identity/owner mismatch")
                    await self.processor.process(record, worker_id=self.worker_id)
                    marked = await self.repository.mark_outbox_delivered(
                        tenant_id=tenant_id, event_id=record.event_id, worker_id=self.worker_id,
                    )
                    if not marked:
                        raise RuntimeError("outbox delivery lease expired or was reassigned")
                    delivered += 1
                except Exception as exc:
                    failed += 1
                    try:
                        await self.repository.release_outbox(
                            tenant_id=tenant_id, event_id=record.event_id,
                            worker_id=self.worker_id, error=type(exc).__name__,
                        )
                    except Exception:
                        logger.exception("Failed to release ACL outbox event %s", record.event_id)
                    logger.warning("ACL outbox event remains retryable: event_id=%s error=%s",
                                   record.event_id, type(exc).__name__)
        return AclOutboxBatchResult(claimed=claimed, delivered=delivered, failed=failed)

    async def run_forever(self, tenant_source: TenantIdSource, *, poll_seconds: float = 5.0) -> None:
        if poll_seconds <= 0:
            raise ValueError("poll_seconds must be positive")
        while True:
            try:
                await self.run_once(await tenant_source.tenant_ids())
            except Exception as exc:
                logger.error("ACL outbox polling failed (%s); retrying", type(exc).__name__)
            await asyncio.sleep(poll_seconds)
