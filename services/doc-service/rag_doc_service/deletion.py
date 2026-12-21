"""Idempotent document deletion orchestration.

The repository owns authorization, the DELETING transition, ACL-version bump,
operation idempotency, and trusted deletion-context reads. External side effects
are always driven by exact persisted identifiers; never delete by broad filters.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from rag_contracts.ports.interfaces import ObjectStore, VectorStore


class DeletionStep(StrEnum):
    VECTORS = "vectors"
    CSV_DATASET = "csv_dataset"
    OBJECT = "object"


@dataclass(frozen=True, slots=True)
class DeletionOperation:
    operation_id: str
    state: str
    vectors_deleted: bool = False
    csv_dataset_deleted: bool = False
    object_deleted: bool = False


@dataclass(frozen=True, slots=True)
class DeletionContext:
    tenant_id: str
    document_id: str
    source_type: str
    object_key: str
    vector_ids: tuple[str, ...]
    csv_dataset_id: str | None = None
    csv_table_name: str | None = None


class DeletionRepository(Protocol):
    """Durable adapter; begin_delete must commit DELETING + acl_version + operation atomically."""

    async def begin_delete(
        self, *, tenant_id: str, document_id: str, actor_id: str,
        idempotency_key: str,
    ) -> DeletionOperation: ...

    async def load_deletion_context(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionContext: ...

    async def delete_csv_dataset(
        self, *, tenant_id: str, operation_id: str,
        dataset_id: str, table_name: str,
    ) -> None:
        """Drop server-generated view/table and remove registry row transactionally."""

    async def mark_step_complete(
        self, *, tenant_id: str, operation_id: str, step: DeletionStep
    ) -> None: ...

    async def complete_delete(self, *, tenant_id: str, operation_id: str) -> None: ...


class MissingDeletionManifest(RuntimeError):
    """Raised when no trusted persisted manifest is available; deletion fails closed."""


class InvalidDeletionContext(RuntimeError):
    """Raised when persisted identifiers are incomplete or inconsistent."""


class DocumentDeletionCoordinator:
    def __init__(
        self, *, repository: DeletionRepository,
        vector_store: VectorStore, object_store: ObjectStore,
    ) -> None:
        self.repository = repository
        self.vector_store = vector_store
        self.object_store = object_store

    async def delete(
        self, *, tenant_id: str, document_id: str, actor_id: str,
        idempotency_key: str,
    ) -> DeletionOperation:
        if not all((tenant_id, document_id, actor_id, idempotency_key)):
            raise ValueError("tenant_id, document_id, actor_id and idempotency_key are required")

        operation = await self.repository.begin_delete(
            tenant_id=tenant_id,
            document_id=document_id,
            actor_id=actor_id,
            idempotency_key=idempotency_key,
        )
        if operation.state == "DELETED":
            return operation
        if operation.state != "DELETING":
            raise InvalidDeletionContext("repository returned an unsupported deletion state")

        context = await self.repository.load_deletion_context(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )
        if context.source_type not in {"pdf", "csv"}:
            raise InvalidDeletionContext("persisted source_type is unsupported")
        if (
            context.tenant_id != tenant_id
            or context.document_id != document_id
            or not context.object_key
        ):
            raise InvalidDeletionContext("persisted deletion context does not match the request")
        if not context.vector_ids or any(not item for item in context.vector_ids):
            raise MissingDeletionManifest("trusted chunk manifest is missing or empty")
        if len(set(context.vector_ids)) != len(context.vector_ids):
            raise InvalidDeletionContext("trusted chunk manifest contains duplicate IDs")

        if not operation.vectors_deleted:
            await self.vector_store.delete(tenant_id, context.vector_ids)
            await self.repository.mark_step_complete(
                tenant_id=tenant_id, operation_id=operation.operation_id,
                step=DeletionStep.VECTORS,
            )

        if context.source_type == "csv" and not operation.csv_dataset_deleted:
            if not context.csv_dataset_id or not context.csv_table_name:
                raise InvalidDeletionContext("CSV deletion requires persisted dataset and table identifiers")
            await self.repository.delete_csv_dataset(
                tenant_id=tenant_id,
                operation_id=operation.operation_id,
                dataset_id=context.csv_dataset_id,
                table_name=context.csv_table_name,
            )
            await self.repository.mark_step_complete(
                tenant_id=tenant_id, operation_id=operation.operation_id,
                step=DeletionStep.CSV_DATASET,
            )

        if not operation.object_deleted:
            await self.object_store.delete(context.object_key)
            await self.repository.mark_step_complete(
                tenant_id=tenant_id, operation_id=operation.operation_id,
                step=DeletionStep.OBJECT,
            )

        await self.repository.complete_delete(
            tenant_id=tenant_id, operation_id=operation.operation_id
        )
        return DeletionOperation(
            operation_id=operation.operation_id,
            state="DELETED",
            vectors_deleted=True,
            csv_dataset_deleted=(context.source_type == "csv"),
            object_deleted=True,
        )
