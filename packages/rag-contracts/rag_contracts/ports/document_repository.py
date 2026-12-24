"""Durable document repository contracts shared by doc-service and workers."""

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
class DocumentListing:
    """Bounded tenant candidate page and truthful extra-candidate signal."""

    documents: tuple[DocumentSnapshot, ...]
    truncated: bool


class DocumentVersionUnavailable(RuntimeError):
    """A document has no authoritative current-version pointer yet."""


@dataclass(frozen=True, slots=True)
class CsvSchemaColumn:
    name: str
    data_type: str
    nullable: bool
    masked: bool


@dataclass(frozen=True, slots=True)
class CsvSchemaSnapshot:
    dataset_id: str
    doc_id: str
    columns: tuple[CsvSchemaColumn, ...]
    truncated: bool = False


class CsvSchemaUnavailable(RuntimeError):
    """The registry-backed generated masked CSV view is unavailable or inconsistent."""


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


@dataclass(frozen=True, slots=True)
class DeletionManifestRecord:
    doc_version_hash: str
    index_version: str
    chunk_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DeletionVersionRecord:
    doc_version_hash: str
    object_key: str
    manifests: tuple[DeletionManifestRecord, ...]


@dataclass(frozen=True, slots=True)
class DeletionCsvDatasetRecord:
    dataset_id: str
    schema_name: str
    table_name: str
    view_name: str


@dataclass(frozen=True, slots=True)
class DocumentDeletionSnapshot:
    tenant_id: str
    doc_id: str
    operation_id: str
    versions: tuple[DeletionVersionRecord, ...]
    csv_datasets: tuple[DeletionCsvDatasetRecord, ...]


DeletionResourceType = Literal["vectors", "object"]
DeletionProgressResourceType = Literal["vectors", "object", "csv_dataset"]


@dataclass(frozen=True, slots=True)
class DeletionResourceProgress:
    resource_type: DeletionProgressResourceType
    resource_key: str
    completed: bool


@dataclass(frozen=True, slots=True)
class DeletionContext:
    """Trusted deletion inputs loaded from PostgreSQL, never caller-supplied."""

    tenant_id: str
    doc_id: str
    source_type: SourceType
    doc_version_hash: str
    object_key: str
    chunk_ids: tuple[str, ...]
    dataset_id: str | None = None
    table_name: str | None = None
    view_name: str | None = None


@dataclass(frozen=True, slots=True)
class AclSyncLease:
    tenant_id: str
    doc_id: str
    owner_id: str
    fencing_token: int
    lease_until: str


@dataclass(frozen=True, slots=True)
class ChunkManifestRecord:
    """Exact persisted chunk IDs for one immutable document/index version."""

    tenant_id: str
    doc_id: str
    doc_version_hash: str
    index_version: str
    chunk_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not all((self.tenant_id, self.doc_id, self.doc_version_hash, self.index_version)):
            raise ValueError("manifest identity fields are required")
        normalized = tuple(self.chunk_ids)
        if not normalized or any(not chunk_id for chunk_id in normalized):
            raise ValueError("manifest chunk_ids must be non-empty")
        if len(set(normalized)) != len(normalized):
            raise ValueError("manifest chunk_ids must be unique")
        object.__setattr__(self, "chunk_ids", normalized)


@dataclass(frozen=True, slots=True)
class IngestCompletionResult:
    """Durable manifest plus whether this call replayed an identical completion."""

    manifest: ChunkManifestRecord
    already_completed: bool


class DocumentRepository(Protocol):
    """Async tenant-scoped persistence port; adapters own transaction boundaries."""

    async def create_document(self, document: DocumentCreate) -> DocumentSnapshot: ...
    async def get_document(self, tenant_id: str, doc_id: str) -> DocumentSnapshot | None: ...
    async def list_documents(
        self, tenant_id: str, *, source_type: SourceType | None = None, limit: int = 500
    ) -> DocumentListing: ...
    async def get_csv_schema(self, tenant_id: str, dataset_id: str) -> CsvSchemaSnapshot | None: ...

    async def get_ingest_context(self, tenant_id: str, doc_id: str) -> DocumentIngestContext: ...
    async def get_status(self, tenant_id: str, doc_id: str) -> IngestStatus: ...

    async def complete_upload(
        self, *, tenant: TenantContext, doc_id: str, schema_version: str,
        index_version: str, s3_uri: str, expected_size_bytes: int,
        expected_checksum_sha256: str,
    ) -> IngestJob: ...

    async def transition_status(
        self, *, tenant_id: str, doc_id: str, expected: Sequence[IngestStatus],
        target: IngestStatus,
    ) -> bool: ...

    async def update_acl(
        self, *, tenant: TenantContext, doc_id: str, update: AclUpdate
    ) -> tuple[int, int]: ...

    async def resolve_acl(
        self, tenant_id: str, principal_id: str
    ) -> tuple[frozenset[str], int]: ...

    async def set_principal_groups(
        self, *, tenant_id: str, principal_id: str, groups: Sequence[str]
    ) -> int: ...

    async def can_access(self, tenant_id: str, principal_id: str, doc_id: str) -> bool: ...
    async def get_active_index(self, tenant_id: str) -> str: ...

    async def set_active_index(
        self, tenant_id: str, index_version: str, *, expected: str | None = None
    ) -> bool: ...

    async def get_chunk_manifest(
        self, tenant_id: str, doc_id: str, doc_version_hash: str, index_version: str
    ) -> tuple[str, ...] | None: ...

    async def put_chunk_manifest(
        self, tenant_id: str, doc_id: str, doc_version_hash: str,
        index_version: str, chunk_ids: Sequence[str],
    ) -> None: ...

    async def list_chunk_manifests(
        self, tenant_id: str, doc_id: str
    ) -> tuple[ChunkManifestRecord, ...]: ...

    async def complete_ingest(
        self, tenant_id: str, doc_id: str, event_id: str,
        doc_version_hash: str, index_version: str, chunk_ids: Sequence[str],
    ) -> IngestCompletionResult: ...

    # Tenant-scoped polling: trusted scheduler supplies tenant_id. The adapter sets
    # app.tenant_id transaction-locally and claims with FOR UPDATE SKIP LOCKED.
    async def claim_outbox(
        self, *, tenant_id: str, event_type: str, worker_id: str,
        limit: int = 100, lease_seconds: int = 60,
    ) -> list[OutboxRecord]: ...

    # Ack/release MUST require matching tenant + owner and an unexpired lease.
    # Expired or reassigned leases return False; they must never acknowledge another worker's claim.
    async def mark_outbox_delivered(
        self, *, tenant_id: str, event_id: str, worker_id: str
    ) -> bool: ...

    async def release_outbox(
        self, *, tenant_id: str, event_id: str, worker_id: str, error: str
    ) -> bool: ...

    async def get_deletion_progress(
        self, tenant_id: str, doc_id: str, idempotency_key: str
    ) -> DeletionProgress | None: ...

    # A tenant-scoped idempotency key is bound to one doc_id. Same tenant/doc/key
    # reuses the operation; same tenant/key with a different doc_id raises conflict.
    # Authorization, DELETING, tenant acl_version increment and operation creation
    # must commit in one transaction.
    async def begin_deletion(
        self, *, tenant: TenantContext, doc_id: str, idempotency_key: str
    ) -> DeletionProgress: ...

    # Immutable all-version snapshot and per-resource progress (QA-0030).
    # Snapshot creation/read is one tenant-RLS-scoped consistent transaction and
    # persists an immutable operation snapshot; retries never re-enumerate resources.
    async def load_deletion_snapshot(
        self, *, tenant_id: str, operation_id: str
    ) -> DocumentDeletionSnapshot: ...

    async def list_deletion_resource_progress(
        self, *, tenant_id: str, operation_id: str
    ) -> tuple[DeletionResourceProgress, ...]: ...

    async def delete_csv_dataset_resource_atomic(
        self, *, tenant_id: str, operation_id: str, dataset_id: str
    ) -> DeletionResourceProgress: ...

    async def record_deletion_resource_completed(
        self, *, tenant_id: str, operation_id: str,
        resource_type: DeletionResourceType, resource_key: str,
    ) -> DeletionResourceProgress: ...

    # Load exact version/object/manifest and CSV identifiers from durable rows.
    # Missing or incomplete manifest/context fails closed; callers cannot supply IDs.
    async def load_deletion_context(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionContext: ...

    # In one transaction drop only server-generated CSV view/table identifiers,
    # remove registry row and mark csv_dataset deletion progress. No-op on safe replay.
    async def delete_csv_dataset_atomic(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionProgress: ...

    async def record_deletion_step(
        self, *, tenant_id: str, operation_id: str, step: DeletionStep
    ) -> DeletionProgress: ...

    async def fail_deletion(
        self, *, tenant_id: str, operation_id: str, error: str
    ) -> DeletionProgress: ...

    async def complete_deletion(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionProgress: ...

    # Cross-replica per-document ACL ordering. Acquisition increments a durable
    # fencing token whenever a new lease is granted. Same-owner renewal retains it.
    async def acquire_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        lease_seconds: int = 60,
    ) -> AclSyncLease | None: ...

    async def renew_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        fencing_token: int, lease_seconds: int = 60,
    ) -> AclSyncLease | None: ...

    # Check owner + fencing token + unexpired lease and return current ACL revision.
    # Consumer must call before every bounded vector batch and compare latest revision.
    async def validate_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        fencing_token: int,
    ) -> int | None: ...

    async def release_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        fencing_token: int,
    ) -> bool: ...
