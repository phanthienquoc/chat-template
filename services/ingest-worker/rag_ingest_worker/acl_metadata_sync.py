"""Idempotent Pinecone ACL metadata synchronization from durable outbox records."""

from __future__ import annotations

import asyncio
from typing import Protocol

from rag_contracts.ports.document_repository import (
    DocumentRepository,
    DocumentSnapshot,
    OutboxRecord,
)


class VectorMetadataUpdater(Protocol):
    async def update_metadata(
        self, namespace: str, vector_id: str, metadata: dict[str, object]
    ) -> None: ...


class AclMetadataSyncProcessor:
    def __init__(
        self,
        *,
        repository: DocumentRepository,
        vector_store: VectorMetadataUpdater,
        batch_size: int = 100,
        concurrency: int = 4,
        max_revision_refreshes: int = 3,
    ) -> None:
        if not 1 <= batch_size <= 100:
            raise ValueError("batch_size must be between 1 and 100")
        if not 1 <= concurrency <= 4:
            raise ValueError("concurrency must be between 1 and 4")
        if max_revision_refreshes < 1:
            raise ValueError("max_revision_refreshes must be positive")
        self.repository = repository
        self.vector_store = vector_store
        self.batch_size = batch_size
        self.concurrency = concurrency
        self.max_revision_refreshes = max_revision_refreshes
        self._process_lock = asyncio.Lock()

    async def process(self, event: OutboxRecord) -> int:
        async with self._process_lock:
            return await self._process(event)

    async def _process(self, event: OutboxRecord) -> int:
        if event.event_type != "document.acl.sync.requested":
            raise ValueError("unsupported outbox event type")
        tenant_id = self._required_text(event.payload, "tenant_id")
        doc_id = self._required_text(event.payload, "doc_id")
        version_hash = self._required_text(event.payload, "doc_version_hash")
        index_version = self._required_text(event.payload, "index_version")
        if tenant_id != event.tenant_id:
            raise ValueError("outbox tenant does not match event tenant")
        document = await self.repository.get_document(tenant_id, doc_id)
        if document is None:
            raise ValueError("ACL sync document does not exist")
        if document.tenant_id != tenant_id or document.doc_id != doc_id:
            raise ValueError("repository returned a mismatched document identity")
        chunk_ids = await self.repository.get_chunk_manifest(
            tenant_id, doc_id, version_hash, index_version
        )
        if chunk_ids is None:
            raise ValueError("ACL sync requires a persisted chunk manifest")
        ids = tuple(chunk_ids)
        if any(not vector_id for vector_id in ids) or len(set(ids)) != len(ids):
            raise ValueError("chunk manifest contains empty or duplicate vector IDs")
        if not ids:
            return document.acl_revision
        semaphore = asyncio.Semaphore(self.concurrency)
        for _ in range(self.max_revision_refreshes):
            document = await self.repository.get_document(tenant_id, doc_id)
            if document is None:
                raise ValueError("ACL sync document disappeared")
            metadata = self._metadata(document, version_hash, index_version)
            for offset in range(0, len(ids), self.batch_size):
                batch = ids[offset : offset + self.batch_size]
                await asyncio.gather(
                    *(self._update(semaphore, tenant_id, vector_id, metadata) for vector_id in batch)
                )
            latest = await self.repository.get_document(tenant_id, doc_id)
            if latest is None:
                raise ValueError("ACL sync document disappeared after metadata update")
            if latest.acl_revision == document.acl_revision:
                return document.acl_revision
            if latest.acl_revision < document.acl_revision:
                raise RuntimeError("document ACL revision moved backwards")
        raise RuntimeError("document ACL changed repeatedly during metadata synchronization")

    async def _update(
        self, semaphore: asyncio.Semaphore, namespace: str, vector_id: str,
        metadata: dict[str, object],
    ) -> None:
        async with semaphore:
            await self.vector_store.update_metadata(namespace, vector_id, metadata)

    @staticmethod
    def _required_text(payload: dict[str, object], name: str) -> str:
        value = payload.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"outbox payload requires {name}")
        return value

    @staticmethod
    def _metadata(
        document: DocumentSnapshot, version_hash: str, index_version: str
    ) -> dict[str, object]:
        return {
            "tenant_id": document.tenant_id,
            "doc_id": document.doc_id,
            "doc_version_hash": version_hash,
            "source_type": document.source_type.value,
            "index_version": index_version,
            "visibility": document.visibility,
            "owner_id": document.owner_id,
            "allowed_users": list(document.allowed_users),
            "allowed_groups": list(document.allowed_groups),
            "classification": document.classification,
            "acl_revision": document.acl_revision,
        }
