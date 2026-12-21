"""Durable document repository contracts shared by doc-service and ingest-worker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate, DocumentIngestContext


@dataclass(frozen=True, slots=True)
class DocumentCreate:
    tenant_id: str
    doc_id: str
    owner_id: str
    filename: str
    source_type: SourceType
    object_key: str
    checksum_sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class DocumentSnapshot:
    tenant_id: str
    doc_id: str
    owner_id: str
    filename: str
    source_type: SourceType
    object_key: str
    checksum_sha256: str
    size_bytes: int
    status: IngestStatus
    event_id: str | None
    visibility: str
    allowed_users: tuple[str, ...]
    allowed_groups: tuple[str, ...]
    classification: str
    acl_revision: int
    doc_version_hash: str


@dataclass(frozen=True, slots=True)
class OutboxRecord:
    event_id: str
    tenant_id: str
    event_type: str
    payload: dict[str, object]
    created_at: str
    attempts: int


@dataclass(frozen=True, slots=True)
class DeletionProgress:
    operation_id: str
    tenant_id: str
    doc_id: str
    idempotency_key: str
    state: str
    vectors_deleted: bool
    csv_dataset_deleted: bool
    object_deleted: bool


class DocumentRepository(Protocol):
    """Async tenant-scoped persistence port; implementations own DB transactions."""

    async def create_document(self, document: DocumentCreate) -> DocumentSnapshot: ...

    async def get_document(
        self, tenant_id: str, doc_id: str
    ) -> DocumentSnapshot | None: ...

    async def get_ingest_context(
        self, tenant_id: str, doc_id: str
    ) -> DocumentIngestContext: ...

    async def get_status(self, tenant_id: str, doc_id: str) -> IngestStatus: ...

    async def complete_upload(
        self,
        *,
        tenant: TenantContext,
        doc_id: str,
        schema_version: str,
        index_version: str,
        s3_uri: str,
        expected_size_bytes: int,
        expected_checksum_sha256: str,
    ) -> IngestJob: ...

    async def transition_status(
        self,
        *,
        tenant_id: str,
        doc_id: str,
        expected: Sequence[IngestStatus],
        target: IngestStatus,
    ) -> bool: ...

    async def update_acl(
        self, *, tenant: TenantContext, doc_id: str, update: AclUpdate
    ) -> tuple[int, int]: ...

    async def resolve_acl(self, tenant_id: str, principal_id: str) -> tuple[frozenset[str], int]: ...

    async def can_access(
        self, tenant_id: str, principal_id: str, doc_id: str
    ) -> bool: ...

    async def get_active_index(self, tenant_id: str) -> str: ...

    async def set_active_index(
        self, tenant_id: str, index_version: str, *, expected: str | None = None
    ) -> bool: ...

    async def get_chunk_manifest(
        self, tenant_id: str, doc_id: str, doc_version_hash: str, index_version: str
    ) -> tuple[str, ...] | None: ...

    async def put_chunk_manifest(
        self,
        tenant_id: str,
        doc_id: str,
        doc_version_hash: str,
        index_version: str,
        chunk_ids: Sequence[str],
    ) -> None: ...

    async def claim_outbox(self, *, limit: int = 100) -> list[OutboxRecord]: ...

    async def mark_outbox_delivered(self, event_id: str) -> bool: ...

    async def get_deletion_progress(
        self, tenant_id: str, doc_id: str, idempotency_key: str
    ) -> DeletionProgress | None: ...
