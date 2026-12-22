"""Retry-safe document deletion orchestration over the shared repository port.

Authorization, DELETING + ACL-epoch mutation, idempotency and trusted context
loading are repository responsibilities. This coordinator performs only
external side effects and records each completed step durably.
"""
from __future__ import annotations

from rag_contracts.auth import TenantContext
from rag_contracts.events import SourceType
from rag_contracts.ports.document_repository import (
    DeletionContext,
    DeletionProgress,
    DocumentRepository,
)
from rag_contracts.ports.interfaces import ObjectStore, VectorStore


class MissingDeletionManifest(RuntimeError):
    """Raised when the trusted persisted chunk manifest is absent or empty."""


class InvalidDeletionContext(RuntimeError):
    """Raised when persisted deletion identity or identifiers are inconsistent."""


class DocumentDeletionCoordinator:
    """Coordinate exact-ID vector, atomic CSV and exact-object deletion.

    The first repository call must atomically authorize owner/admin, transition
    the document to DELETING, increment the tenant ACL epoch, and create/reuse
    the tenant+document-bound idempotent operation.
    """

    def __init__(
        self,
        *,
        repository: DocumentRepository,
        vector_store: VectorStore,
        object_store: ObjectStore,
    ) -> None:
        self.repository = repository
        self.vector_store = vector_store
        self.object_store = object_store

    async def delete(
        self,
        *,
        tenant: TenantContext,
        doc_id: str,
        idempotency_key: str,
    ) -> DeletionProgress:
        if not doc_id or not idempotency_key:
            raise ValueError("doc_id and idempotency_key are required")

        progress = await self.repository.begin_deletion(
            tenant=tenant,
            doc_id=doc_id,
            idempotency_key=idempotency_key,
        )
        if progress.tenant_id != tenant.tenant_id or progress.doc_id != doc_id:
            raise InvalidDeletionContext("repository returned an operation for another tenant/document")
        if progress.state == "DELETED":
            return progress
        if progress.state != "DELETING":
            raise InvalidDeletionContext("repository returned an unsupported deletion state")

        try:
            context = await self.repository.load_deletion_context(
                tenant_id=tenant.tenant_id,
                operation_id=progress.operation_id,
            )
            self._validate_context(context, tenant_id=tenant.tenant_id, doc_id=doc_id)

            if not progress.vectors_deleted:
                await self.vector_store.delete(tenant.tenant_id, context.chunk_ids)
                progress = await self.repository.record_deletion_step(
                    tenant_id=tenant.tenant_id,
                    operation_id=progress.operation_id,
                    step="vectors",
                )

            if context.source_type == SourceType.CSV and not progress.csv_dataset_deleted:
                # Adapter performs DROP of server-generated identifiers, registry
                # removal and progress update in one transaction. No SQL here.
                if not context.dataset_id or not (context.table_name or context.view_name):
                    raise InvalidDeletionContext(
                        "CSV deletion context lacks persisted dataset/table identifiers"
                    )
                progress = await self.repository.delete_csv_dataset_atomic(
                    tenant_id=tenant.tenant_id,
                    operation_id=progress.operation_id,
                )

            if not progress.object_deleted:
                # The exact object key comes only from the trusted repository row.
                await self.object_store.delete(context.object_key)
                progress = await self.repository.record_deletion_step(
                    tenant_id=tenant.tenant_id,
                    operation_id=progress.operation_id,
                    step="object",
                )

            return await self.repository.complete_deletion(
                tenant_id=tenant.tenant_id,
                operation_id=progress.operation_id,
            )
        except Exception as exc:
            # Keep the original exception visible to the caller. Persist only the
            # exception class, never provider payloads, credentials or raw content.
            try:
                await self.repository.fail_deletion(
                    tenant_id=tenant.tenant_id,
                    operation_id=progress.operation_id,
                    error=type(exc).__name__,
                )
            except Exception:
                # The durable operation remains DELETING and can be reconciled.
                pass
            raise

    @staticmethod
    def _validate_context(
        context: DeletionContext, *, tenant_id: str, doc_id: str
    ) -> None:
        if (
            context.tenant_id != tenant_id
            or context.doc_id != doc_id
            or not context.doc_version_hash
            or not context.object_key
        ):
            raise InvalidDeletionContext(
                "trusted deletion context does not match tenant/document identity"
            )
        if context.source_type not in {SourceType.PDF, SourceType.CSV}:
            raise InvalidDeletionContext("trusted deletion context has an unsupported source type")
        if not context.chunk_ids or any(not chunk_id for chunk_id in context.chunk_ids):
            raise MissingDeletionManifest("trusted chunk manifest is missing or empty")
        if len(set(context.chunk_ids)) != len(context.chunk_ids):
            raise InvalidDeletionContext("trusted chunk manifest contains duplicate IDs")
