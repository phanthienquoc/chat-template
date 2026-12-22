"""Lease-guarded, manifest-scoped ACL metadata synchronization."""

from __future__ import annotations

import asyncio
from typing import Protocol

from rag_contracts.events import IngestStatus
from rag_contracts.ports.document_repository import DocumentRepository, DocumentSnapshot, OutboxRecord


class VectorMetadataUpdater(Protocol):
    async def update_metadata(self, namespace: str, vector_id: str, metadata: dict[str, object]) -> None: ...


class AclMetadataSyncProcessor:
    def __init__(self, *, repository: DocumentRepository, vector_store: VectorMetadataUpdater,
                 batch_size: int = 100, concurrency: int = 4, lease_seconds: int = 60) -> None:
        if not 1 <= batch_size <= 100:
            raise ValueError("batch_size must be between 1 and 100")
        if not 1 <= concurrency <= 4:
            raise ValueError("concurrency must be between 1 and 4")
        if lease_seconds < 5:
            raise ValueError("lease_seconds must be at least 5")
        self.repository = repository
        self.vector_store = vector_store
        self.batch_size = batch_size
        self.concurrency = concurrency
        self.lease_seconds = lease_seconds

    async def process(self, event: OutboxRecord, *, worker_id: str) -> int:
        if event.event_type != "document.acl.sync.requested":
            raise ValueError("unsupported outbox event type")
        if not worker_id or event.lease_owner != worker_id:
            raise PermissionError("outbox event is not leased by this worker")
        tenant_id = self._required_text(event.payload, "tenant_id")
        doc_id = self._required_text(event.payload, "doc_id")
        version_hash = self._required_text(event.payload, "doc_version_hash")
        index_version = self._required_text(event.payload, "index_version")
        if tenant_id != event.tenant_id:
            raise ValueError("outbox tenant does not match claimed tenant")

        lease = await self.repository.acquire_acl_sync_lease(
            tenant_id=tenant_id, doc_id=doc_id, owner_id=worker_id,
            lease_seconds=self.lease_seconds,
        )
        if lease is None:
            raise RuntimeError("document ACL sync lease is currently owned by another worker")
        if (lease.tenant_id, lease.doc_id, lease.owner_id) != (tenant_id, doc_id, worker_id):
            raise RuntimeError("repository returned an ACL lease for a different owner or document")
        succeeded = False
        final_revision = -1
        try:
            ids = await self.repository.get_chunk_manifest(tenant_id, doc_id, version_hash, index_version)
            if ids is None:
                raise ValueError("ACL sync requires a persisted chunk manifest")
            vector_ids = tuple(ids)
            if not vector_ids or any(not value for value in vector_ids) or len(set(vector_ids)) != len(vector_ids):
                raise ValueError("chunk manifest must contain unique non-empty vector IDs")
            semaphore = asyncio.Semaphore(self.concurrency)
            for offset in range(0, len(vector_ids), self.batch_size):
                renewed = await self.repository.renew_acl_sync_lease(
                    tenant_id=tenant_id, doc_id=doc_id, owner_id=worker_id,
                    fencing_token=lease.fencing_token, lease_seconds=self.lease_seconds,
                )
                if (
                    renewed is None
                    or renewed.fencing_token != lease.fencing_token
                    or (renewed.tenant_id, renewed.doc_id, renewed.owner_id)
                    != (tenant_id, doc_id, worker_id)
                ):
                    raise RuntimeError("ACL sync lease was lost before batch")
                before_revision = await self.repository.validate_acl_sync_lease(
                    tenant_id=tenant_id, doc_id=doc_id, owner_id=worker_id,
                    fencing_token=lease.fencing_token,
                )
                if before_revision is None:
                    raise RuntimeError("ACL sync lease validation failed before batch")
                document = await self._load_document(tenant_id, doc_id)
                if document.acl_revision != before_revision:
                    raise RuntimeError("ACL revision changed while loading pre-batch snapshot")
                metadata = self._metadata(document, version_hash, index_version)
                batch = vector_ids[offset:offset + self.batch_size]
                await asyncio.gather(*(self._update(semaphore, tenant_id, vector_id, metadata) for vector_id in batch))
                after_revision = await self.repository.validate_acl_sync_lease(
                    tenant_id=tenant_id, doc_id=doc_id, owner_id=worker_id,
                    fencing_token=lease.fencing_token,
                )
                if after_revision is None:
                    raise RuntimeError("ACL sync lease was lost after Pinecone batch")
                latest = await self._load_document(tenant_id, doc_id)
                if after_revision != before_revision or latest.acl_revision != before_revision:
                    raise RuntimeError("ACL revision changed during Pinecone batch; retry latest state")
                final_revision = before_revision
            succeeded = True
        finally:
            released = await self.repository.release_acl_sync_lease(
                tenant_id=tenant_id, doc_id=doc_id, owner_id=worker_id,
                fencing_token=lease.fencing_token,
            )
            if succeeded and not released:
                raise RuntimeError("ACL sync lease was lost before completion")
        return final_revision

    async def _load_document(self, tenant_id: str, doc_id: str) -> DocumentSnapshot:
        document = await self.repository.get_document(tenant_id, doc_id)
        if document is None or document.tenant_id != tenant_id or document.doc_id != doc_id:
            raise ValueError("ACL sync document is missing or has mismatched identity")
        if document.status in {IngestStatus.DELETING, IngestStatus.DELETED}:
            raise PermissionError("document is being deleted")
        return document

    async def _update(self, semaphore: asyncio.Semaphore, namespace: str,
                      vector_id: str, metadata: dict[str, object]) -> None:
        async with semaphore:
            await self.vector_store.update_metadata(namespace, vector_id, metadata)

    @staticmethod
    def _required_text(payload: dict[str, object], name: str) -> str:
        value = payload.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"outbox payload requires {name}")
        return value

    @staticmethod
    def _metadata(document: DocumentSnapshot, version_hash: str,
                  index_version: str) -> dict[str, object]:
        return {
            "tenant_id": document.tenant_id, "doc_id": document.doc_id,
            "doc_version_hash": version_hash, "source_type": document.source_type.value,
            "index_version": index_version, "visibility": document.visibility,
            "owner_id": document.owner_id, "allowed_users": list(document.allowed_users),
            "allowed_groups": list(document.allowed_groups),
            "classification": document.classification, "acl_revision": document.acl_revision,
        }
