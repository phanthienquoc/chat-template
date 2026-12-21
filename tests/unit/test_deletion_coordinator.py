from dataclasses import replace

import pytest

from rag_doc_service.deletion import (
    DeletionContext,
    DeletionOperation,
    DeletionStep,
    DocumentDeletionCoordinator,
    MissingDeletionManifest,
    InvalidDeletionContext,
)


class FakeRepository:
    def __init__(self, *, source_type="pdf", vector_ids=("chunk-1", "chunk-2")):
        self.operation = DeletionOperation("op-1", "DELETING")
        self.context = DeletionContext(
            tenant_id="tenant-a",
            document_id="doc-a",
            source_type=source_type,
            object_key="tenant-a/doc-a/report.pdf",
            vector_ids=vector_ids,
            csv_dataset_id="dataset-a" if source_type == "csv" else None,
            csv_table_name="csv_tenant_a_dataset_a" if source_type == "csv" else None,
        )
        self.calls = []
        self.fail_step = None

    async def begin_delete(self, **kwargs):
        self.calls.append(("begin", kwargs))
        return self.operation

    async def load_deletion_context(self, **kwargs):
        self.calls.append(("context", kwargs))
        return self.context

    async def delete_csv_dataset(self, **kwargs):
        self.calls.append(("csv", kwargs))
        if self.fail_step == "csv":
            raise RuntimeError("csv cleanup failed")
        self.operation = replace(self.operation, csv_dataset_deleted=True)

    async def mark_step_complete(self, *, tenant_id, operation_id, step):
        self.calls.append(("mark", step))
        if step == DeletionStep.VECTORS:
            self.operation = replace(self.operation, vectors_deleted=True)
        elif step == DeletionStep.CSV_DATASET:
            self.operation = replace(self.operation, csv_dataset_deleted=True)
        elif step == DeletionStep.OBJECT:
            self.operation = replace(self.operation, object_deleted=True)

    async def complete_delete(self, **kwargs):
        self.calls.append(("complete", kwargs))


class FakeVectorStore:
    def __init__(self):
        self.calls = []

    async def delete(self, namespace, ids):
        self.calls.append((namespace, tuple(ids)))


class FakeObjectStore:
    def __init__(self):
        self.calls = []

    async def delete(self, key):
        self.calls.append(key)


@pytest.mark.asyncio
async def test_delete_uses_manifest_ids_and_completes_after_all_steps():
    repository = FakeRepository()
    vectors = FakeVectorStore()
    objects = FakeObjectStore()
    coordinator = DocumentDeletionCoordinator(
        repository=repository, vector_store=vectors, object_store=objects
    )

    result = await coordinator.delete(
        tenant_id="tenant-a", document_id="doc-a", actor_id="owner-a",
        idempotency_key="request-1",
    )

    assert vectors.calls == [("tenant-a", ("chunk-1", "chunk-2"))]
    assert objects.calls == ["tenant-a/doc-a/report.pdf"]
    assert repository.calls[-1][0] == "complete"
    assert result.state == "DELETED"


@pytest.mark.asyncio
async def test_csv_cleanup_uses_server_persisted_dataset_identifiers():
    repository = FakeRepository(source_type="csv")
    coordinator = DocumentDeletionCoordinator(
        repository=repository, vector_store=FakeVectorStore(),
        object_store=FakeObjectStore(),
    )

    await coordinator.delete(
        tenant_id="tenant-a", document_id="doc-a", actor_id="owner-a",
        idempotency_key="request-2",
    )

    csv_call = next(call for call in repository.calls if call[0] == "csv")
    assert csv_call[1]["dataset_id"] == "dataset-a"
    assert csv_call[1]["table_name"] == "csv_tenant_a_dataset_a"


@pytest.mark.asyncio
async def test_missing_manifest_fails_closed_before_any_destructive_side_effect():
    repository = FakeRepository(vector_ids=())
    vectors = FakeVectorStore()
    objects = FakeObjectStore()
    coordinator = DocumentDeletionCoordinator(
        repository=repository, vector_store=vectors, object_store=objects
    )

    with pytest.raises(MissingDeletionManifest):
        await coordinator.delete(
            tenant_id="tenant-a", document_id="doc-a", actor_id="owner-a",
            idempotency_key="request-3",
        )

    assert vectors.calls == []
    assert objects.calls == []
    assert not any(call[0] == "complete" for call in repository.calls)


@pytest.mark.asyncio
async def test_partial_retry_skips_completed_vector_step():
    repository = FakeRepository()
    repository.operation = replace(repository.operation, vectors_deleted=True)
    vectors = FakeVectorStore()
    objects = FakeObjectStore()
    coordinator = DocumentDeletionCoordinator(
        repository=repository, vector_store=vectors, object_store=objects
    )

    await coordinator.delete(
        tenant_id="tenant-a", document_id="doc-a", actor_id="owner-a",
        idempotency_key="request-4",
    )

    assert vectors.calls == []
    assert objects.calls == ["tenant-a/doc-a/report.pdf"]


@pytest.mark.asyncio
async def test_csv_failure_does_not_delete_object_or_complete_operation():
    repository = FakeRepository(source_type="csv")
    repository.fail_step = "csv"
    vectors = FakeVectorStore()
    objects = FakeObjectStore()
    coordinator = DocumentDeletionCoordinator(
        repository=repository, vector_store=vectors, object_store=objects
    )

    with pytest.raises(RuntimeError, match="csv cleanup failed"):
        await coordinator.delete(
            tenant_id="tenant-a", document_id="doc-a", actor_id="owner-a",
            idempotency_key="request-5",
        )

    assert vectors.calls == [("tenant-a", ("chunk-1", "chunk-2"))]
    assert objects.calls == []
    assert not any(call[0] == "complete" for call in repository.calls)


@pytest.mark.asyncio
async def test_mismatched_tenant_context_fails_closed():
    repository = FakeRepository()
    repository.context = replace(repository.context, tenant_id="tenant-b")
    vectors = FakeVectorStore()
    objects = FakeObjectStore()
    coordinator = DocumentDeletionCoordinator(
        repository=repository, vector_store=vectors, object_store=objects
    )

    with pytest.raises(InvalidDeletionContext, match="does not match"):
        await coordinator.delete(
            tenant_id="tenant-a", document_id="doc-a", actor_id="owner-a",
            idempotency_key="request-6",
        )

    assert vectors.calls == []
    assert objects.calls == []
