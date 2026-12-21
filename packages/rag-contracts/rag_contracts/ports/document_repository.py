"""Durable document repository contracts shared by doc-service and ingest-worker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, Sequence

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate, DocumentIngestContext


DeletionStep = Literal["vectors", "csv_dataset", "object"]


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
    lease_owner: str
    lease_until: str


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
    last_error: str | None = None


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

    # Tenant-scoped polling: tenant_id is supplied by a trusted scheduler/registry.
    # The adapter sets app.tenant_id transaction-locally and claims rows with SKIP LOCKED.
    async def claim_outbox(
        self, *, tenant_id: str, worker_id: str, limit: int = 100, lease_seconds: int = 60
    ) -> list[OutboxRecord]: ...

    async def mark_outbox_delivered(
        self, *, tenant_id: str, event_id: str, worker_id: str
    ) -> bool: ...

    async def release_outbox(
        self, *, tenant_id: str, event_id: str, worker_id: str, error: str
    ) -> bool: ...

    async def get_deletion_progress(
        self, tenant_id: str, doc_id: str, idempotency_key: str
    ) -> DeletionProgress | None: ...

    # Authorization, DELETING transition, tenant ACL epoch increment and idempotent
    # operation creation/reuse must commit in one tenant-scoped DB transaction.
    async def begin_deletion(
        self, *, tenant: TenantContext, doc_id: str, idempotency_key: str
    ) -> DeletionProgress: ...

    # Persist one completed external side effect. Repeated calls must be idempotent.
    async def record_deletion_step(
        self,
        *,
        tenant_id: str,
        operation_id: str,
        step: DeletionStep,
    ) -> DeletionProgress: ...

    async def fail_deletion(
        self, *, tenant_id: str, operation_id: str, error: str
    ) -> DeletionProgress: ...

    # Must refuse completion unless vectors, CSV (when applicable), and object flags
    # satisfy the operation's required steps.
    async def complete_deletion(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionProgress: ...
