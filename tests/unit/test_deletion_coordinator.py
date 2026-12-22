from dataclasses import replace

import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.events import SourceType
from rag_contracts.ports.document_repository import DeletionContext, DeletionProgress
from rag_doc_service.deletion import (
    DocumentDeletionCoordinator,
    InvalidDeletionContext,
    MissingDeletionManifest,
)


def tenant() -> TenantContext:
    return TenantContext(
        issuer="https://issuer.example",
        subject="owner-a",
        tenant_id="tenant-a",
        audience="rag-api",
        scopes=frozenset({"rag:write"}),
    )


class FakeRepository:
    def __init__(self, *, source_type: SourceType = SourceType.PDF,
                 chunk_ids: tuple[str, ...] = ("chunk-1", "chunk-2")) -> None:
        self.progress = DeletionProgress(
            operation_id="op-1", tenant_id="tenant-a", doc_id="doc-a",
            idempotency_key="request-1", state="DELETING",
            vectors_deleted=False, csv_dataset_deleted=False, object_deleted=False,
        )
        self.context = DeletionContext(
            tenant_id="tenant-a", doc_id="doc-a", source_type=source_type,
            doc_version_hash="version-1", object_key="tenant-a/doc-a/source.pdf",
            chunk_ids=chunk_ids,
            dataset_id="dataset-a" if source_type == SourceType.CSV else None,
            table_name="csv_tenant_a_dataset_a" if source_type == SourceType.CSV else None,
            view_name="csv_tenant_a_dataset_a_masked" if source_type == SourceType.CSV else None,
        )
        self.calls: list[tuple[str, object]] = []
        self.fail_csv = False
        self.fail_mark_object = False

    async def begin_deletion(self, **kwargs: object) -> DeletionProgress:
        self.calls.append(("begin", kwargs))
        return self.progress

    async def load_deletion_context(self, **kwargs: object) -> DeletionContext:
        self.calls.append(("context", kwargs))
        return self.context

    async def record_deletion_step(self, *, tenant_id: str, operation_id: str,
                                   step: str) -> DeletionProgress:
        self.calls.append(("step", step))
        if step == "vectors":
            self.progress = replace(self.progress, vectors_deleted=True)
        elif step == "object":
            if self.fail_mark_object:
                raise RuntimeError("progress store unavailable")
            self.progress = replace(self.progress, object_deleted=True)
        return self.progress

    async def delete_csv_dataset_atomic(self, **kwargs: object) -> DeletionProgress:
        self.calls.append(("csv", kwargs))
        if self.fail_csv:
            raise RuntimeError("csv cleanup failed")
        self.progress = replace(self.progress, csv_dataset_deleted=True)
        return self.progress

    async def complete_deletion(self, **kwargs: object) -> DeletionProgress:
        self.calls.append(("complete", kwargs))
        self.progress = replace(self.progress, state="DELETED")
        return self.progress

    async def fail_deletion(self, **kwargs: object) -> DeletionProgress:
        self.calls.append(("fail", kwargs))
        return self.progress


class FakeVectorStore:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    async def delete(self, namespace: str, ids: tuple[str, ...]) -> None:
        self.calls.append((namespace, tuple(ids)))


class FakeObjectStore:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def delete(self, key: str) -> None:
        self.calls.append(key)


def coordinator(repository: FakeRepository, vectors: FakeVectorStore,
                objects: FakeObjectStore) -> DocumentDeletionCoordinator:
    return DocumentDeletionCoordinator(
        repository=repository, vector_store=vectors, object_store=objects
    )


@pytest.mark.asyncio
async def test_pdf_deletion_uses_exact_manifest_and_object_key_in_order() -> None:
    repo, vectors, objects = FakeRepository(), FakeVectorStore(), FakeObjectStore()
    result = await coordinator(repo, vectors, objects).delete(
        tenant=tenant(), doc_id="doc-a", idempotency_key="request-1"
    )
    assert vectors.calls == [("tenant-a", ("chunk-1", "chunk-2"))]
    assert objects.calls == ["tenant-a/doc-a/source.pdf"]
    assert [name for name, _ in repo.calls if name in {"begin", "csv", "complete"}] == [
        "begin", "complete"
    ]
    assert result.state == "DELETED"


@pytest.mark.asyncio
async def test_csv_cleanup_is_between_vectors_and_object_and_adapter_owned() -> None:
    repo = FakeRepository(source_type=SourceType.CSV)
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    await coordinator(repo, vectors, objects).delete(
        tenant=tenant(), doc_id="doc-a", idempotency_key="request-2"
    )
    names = [name for name, _ in repo.calls]
    assert names.index("csv") > names.index("step")
    assert objects.calls == ["tenant-a/doc-a/source.pdf"]
    assert repo.progress.csv_dataset_deleted is True


@pytest.mark.asyncio
async def test_missing_manifest_fails_closed_before_external_side_effects() -> None:
    repo, vectors, objects = FakeRepository(chunk_ids=()), FakeVectorStore(), FakeObjectStore()
    with pytest.raises(MissingDeletionManifest):
        await coordinator(repo, vectors, objects).delete(
            tenant=tenant(), doc_id="doc-a", idempotency_key="request-3"
        )
    assert vectors.calls == []
    assert objects.calls == []
    assert any(name == "fail" for name, _ in repo.calls)


@pytest.mark.asyncio
async def test_context_tenant_or_document_mismatch_fails_closed() -> None:
    repo, vectors, objects = FakeRepository(), FakeVectorStore(), FakeObjectStore()
    repo.context = replace(repo.context, tenant_id="tenant-b")
    with pytest.raises(InvalidDeletionContext):
        await coordinator(repo, vectors, objects).delete(
            tenant=tenant(), doc_id="doc-a", idempotency_key="request-4"
        )
    assert vectors.calls == []
    assert objects.calls == []


@pytest.mark.asyncio
async def test_duplicate_manifest_ids_fail_closed() -> None:
    repo = FakeRepository(chunk_ids=("chunk-1", "chunk-1"))
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    with pytest.raises(InvalidDeletionContext, match="duplicate IDs"):
        await coordinator(repo, vectors, objects).delete(
            tenant=tenant(), doc_id="doc-a", idempotency_key="request-5"
        )
    assert vectors.calls == []
    assert objects.calls == []


@pytest.mark.asyncio
async def test_retry_skips_durably_completed_steps() -> None:
    repo = FakeRepository()
    repo.progress = replace(repo.progress, vectors_deleted=True, object_deleted=True)
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    result = await coordinator(repo, vectors, objects).delete(
        tenant=tenant(), doc_id="doc-a", idempotency_key="request-6"
    )
    assert vectors.calls == []
    assert objects.calls == []
    assert result.state == "DELETED"


@pytest.mark.asyncio
async def test_csv_failure_preserves_object_and_operation_for_retry() -> None:
    repo = FakeRepository(source_type=SourceType.CSV)
    repo.fail_csv = True
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    with pytest.raises(RuntimeError, match="csv cleanup failed"):
        await coordinator(repo, vectors, objects).delete(
            tenant=tenant(), doc_id="doc-a", idempotency_key="request-7"
        )
    assert vectors.calls == [("tenant-a", ("chunk-1", "chunk-2"))]
    assert objects.calls == []
    assert any(name == "fail" for name, _ in repo.calls)


@pytest.mark.asyncio
async def test_object_progress_failure_retries_object_idempotently() -> None:
    repo = FakeRepository()
    repo.fail_mark_object = True
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    with pytest.raises(RuntimeError, match="progress store unavailable"):
        await coordinator(repo, vectors, objects).delete(
            tenant=tenant(), doc_id="doc-a", idempotency_key="request-8"
        )
    # Object deletion is idempotent and progress wasn't persisted; next run repeats it.
    assert objects.calls == ["tenant-a/doc-a/source.pdf"]
    assert repo.progress.object_deleted is False


@pytest.mark.asyncio
async def test_already_deleted_returns_without_external_calls() -> None:
    repo = FakeRepository()
    repo.progress = replace(repo.progress, state="DELETED")
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    result = await coordinator(repo, vectors, objects).delete(
        tenant=tenant(), doc_id="doc-a", idempotency_key="request-9"
    )
    assert result.state == "DELETED"
    assert vectors.calls == [] and objects.calls == []
    assert [name for name, _ in repo.calls] == ["begin"]


@pytest.mark.asyncio
async def test_required_request_identity_is_validated_before_repository_access() -> None:
    repo, vectors, objects = FakeRepository(), FakeVectorStore(), FakeObjectStore()
    with pytest.raises(ValueError, match="required"):
        await coordinator(repo, vectors, objects).delete(
            tenant=tenant(), doc_id="", idempotency_key="request-10"
        )
    assert repo.calls == []


@pytest.mark.asyncio
async def test_pdf_does_not_run_csv_cleanup() -> None:
    repo, vectors, objects = FakeRepository(), FakeVectorStore(), FakeObjectStore()
    await coordinator(repo, vectors, objects).delete(
        tenant=tenant(), doc_id="doc-a", idempotency_key="request-11"
    )
    assert not any(name == "csv" for name, _ in repo.calls)
