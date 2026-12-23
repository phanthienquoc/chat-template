"""Retry-safe all-version document deletion over the shared repository port."""
from __future__ import annotations

from rag_contracts.auth import TenantContext
from rag_contracts.ports.document_repository import (
    DeletionProgress,
    DocumentDeletionSnapshot,
    DocumentRepository,
)
from rag_contracts.ports.interfaces import ObjectStore, VectorStore


class InvalidDeletionSnapshot(RuntimeError):
    """Raised when the trusted immutable deletion snapshot is incomplete or inconsistent."""


class DocumentDeletionCoordinator:
    """Delete every persisted version using exact IDs and durable resource progress.

    The repository owns authorization, DELETING transition, ACL epoch invalidation,
    tenant+document idempotency, snapshot persistence and atomic CSV cleanup.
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
        if not tenant.tenant_id or not doc_id or not idempotency_key:
            raise ValueError("tenant_id, doc_id and idempotency_key are required")

        progress = await self.repository.begin_deletion(
            tenant=tenant, doc_id=doc_id, idempotency_key=idempotency_key
        )
        if progress.tenant_id != tenant.tenant_id or progress.doc_id != doc_id:
            raise InvalidDeletionSnapshot("repository returned an operation for another tenant/document")
        if progress.state == "DELETED":
            return progress
        if progress.state not in {"DELETING", "RETRYABLE"}:
            raise InvalidDeletionSnapshot("repository returned an unsupported deletion state")

        try:
            snapshot = await self.repository.load_deletion_snapshot(
                tenant_id=tenant.tenant_id, operation_id=progress.operation_id
            )
            self._validate_snapshot(snapshot, tenant_id=tenant.tenant_id, doc_id=doc_id,
                                    operation_id=progress.operation_id)
            stored = await self.repository.list_deletion_resource_progress(
                tenant_id=tenant.tenant_id, operation_id=progress.operation_id
            )
            completed = {(item.resource_type, item.resource_key) for item in stored if item.completed}
            declared = self._resource_keys(snapshot)
            if not completed.issubset(declared):
                raise InvalidDeletionSnapshot("repository progress contains a resource outside the immutable snapshot")

            # Vector resources: one exact manifest at a time, including old indexes.
            for version in snapshot.versions:
                for manifest in version.manifests:
                    key = f"{manifest.doc_version_hash}:{manifest.index_version}"
                    identity = ("vectors", key)
                    if identity in completed:
                        continue
                    if manifest.chunk_ids:
                        await self.vector_store.delete(tenant.tenant_id, manifest.chunk_ids)
                    await self.repository.record_deletion_resource_completed(
                        tenant_id=tenant.tenant_id, operation_id=progress.operation_id,
                        resource_type="vectors", resource_key=key,
                    )
                    completed.add(identity)

            # CSV registry/table/view removal is an atomic repository operation.
            for dataset in snapshot.csv_datasets:
                identity = ("csv_dataset", dataset.dataset_id)
                if identity in completed:
                    continue
                await self.repository.delete_csv_dataset_resource_atomic(
                    tenant_id=tenant.tenant_id,
                    operation_id=progress.operation_id,
                    dataset_id=dataset.dataset_id,
                )
                completed.add(identity)

            # Object deletion is deliberately last and uses only exact persisted keys.
            for version in snapshot.versions:
                identity = ("object", version.object_key)
                if identity in completed:
                    continue
                await self.object_store.delete(version.object_key)
                await self.repository.record_deletion_resource_completed(
                    tenant_id=tenant.tenant_id, operation_id=progress.operation_id,
                    resource_type="object", resource_key=version.object_key,
                )
                completed.add(identity)

            return await self.repository.complete_deletion(
                tenant_id=tenant.tenant_id, operation_id=progress.operation_id
            )
        except Exception as exc:
            try:
                await self.repository.fail_deletion(
                    tenant_id=tenant.tenant_id, operation_id=progress.operation_id,
                    error=type(exc).__name__,
                )
            except Exception:
                # Preserve the primary failure; durable operation remains retryable/reconcilable.
                pass
            raise

    @staticmethod
    def _validate_snapshot(
        snapshot: DocumentDeletionSnapshot, *, tenant_id: str, doc_id: str, operation_id: str
    ) -> None:
        if (snapshot.tenant_id, snapshot.doc_id, snapshot.operation_id) != (
            tenant_id, doc_id, operation_id
        ):
            raise InvalidDeletionSnapshot("snapshot tenant/document/operation identity mismatch")
        if not snapshot.versions:
            raise InvalidDeletionSnapshot("snapshot contains no persisted document versions")

        version_hashes: set[str] = set()
        object_keys: set[str] = set()
        manifest_keys: set[tuple[str, str]] = set()
        for version in snapshot.versions:
            if not version.doc_version_hash or not version.object_key:
                raise InvalidDeletionSnapshot("version is missing immutable hash or exact object key")
            if version.doc_version_hash in version_hashes or version.object_key in object_keys:
                raise InvalidDeletionSnapshot("snapshot contains duplicate version/object identity")
            version_hashes.add(version.doc_version_hash)
            object_keys.add(version.object_key)
            if not version.manifests:
                raise InvalidDeletionSnapshot(
                    "version has no authoritative persisted manifests"
                )
            for manifest in version.manifests:
                if manifest.doc_version_hash != version.doc_version_hash or not manifest.index_version:
                    raise InvalidDeletionSnapshot("manifest does not match its parent immutable version")
                key = (manifest.doc_version_hash, manifest.index_version)
                if key in manifest_keys:
                    raise InvalidDeletionSnapshot("snapshot contains duplicate version/index manifest")
                if not manifest.chunk_ids:
                    raise InvalidDeletionSnapshot("manifest has no authoritative persisted chunk IDs")
                if len(set(manifest.chunk_ids)) != len(manifest.chunk_ids) or any(
                    not chunk_id for chunk_id in manifest.chunk_ids
                ):
                    raise InvalidDeletionSnapshot("manifest contains duplicate or invalid chunk IDs")
                manifest_keys.add(key)

        dataset_ids: set[str] = set()
        for dataset in snapshot.csv_datasets:
            if not all((dataset.dataset_id, dataset.schema_name, dataset.table_name, dataset.view_name)):
                raise InvalidDeletionSnapshot("CSV dataset snapshot has incomplete trusted identifiers")
            if dataset.dataset_id in dataset_ids:
                raise InvalidDeletionSnapshot("snapshot contains duplicate CSV dataset identity")
            dataset_ids.add(dataset.dataset_id)

    @staticmethod
    def _resource_keys(snapshot: DocumentDeletionSnapshot) -> set[tuple[str, str]]:
        keys: set[tuple[str, str]] = set()
        for version in snapshot.versions:
            keys.add(("object", version.object_key))
            for manifest in version.manifests:
                keys.add(("vectors", f"{manifest.doc_version_hash}:{manifest.index_version}"))
        keys.update(("csv_dataset", dataset.dataset_id) for dataset in snapshot.csv_datasets)
        return keys
