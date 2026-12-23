from dataclasses import replace

import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.ports.document_repository import (
    DeletionCsvDatasetRecord, DeletionManifestRecord, DeletionProgress,
    DeletionResourceProgress, DeletionVersionRecord, DocumentDeletionSnapshot,
)
from rag_doc_service.deletion import DocumentDeletionCoordinator, InvalidDeletionSnapshot


def tenant() -> TenantContext:
    return TenantContext(
        issuer="https://issuer.example", subject="owner-a", tenant_id="tenant-a",
        audience="rag-api", scopes=frozenset({"rag:write"}),
    )


def snapshot(*, versions=None, csv_datasets=None):
    return DocumentDeletionSnapshot(
        tenant_id="tenant-a", doc_id="doc-a", operation_id="op-1",
        versions=tuple(versions if versions is not None else (
            DeletionVersionRecord("v1", "tenant-a/doc-a/v1.pdf", (
                DeletionManifestRecord("v1", "idx-a", ("a1", "a2")),
                DeletionManifestRecord("v1", "idx-b", ("b1",)),
            )),
            DeletionVersionRecord("v2", "tenant-a/doc-a/v2.pdf", (
                DeletionManifestRecord("v2", "idx-b", ("c1",)),
            )),
        )),
        csv_datasets=tuple(csv_datasets if csv_datasets is not None else (
            DeletionCsvDatasetRecord("ds-1", "s1", "t1", "v1"),
            DeletionCsvDatasetRecord("ds-2", "s2", "t2", "v2"),
        )),
    )


class FakeRepository:
    def __init__(self, snap=None):
        self.snap = snap or snapshot()
        self.progress = DeletionProgress(
            operation_id="op-1", tenant_id="tenant-a", doc_id="doc-a",
            idempotency_key="key-1", state="DELETING", vectors_deleted=False,
            csv_dataset_deleted=False, object_deleted=False,
        )
        self.done = set()
        self.calls = []
        self.fail_csv = False
        self.fail_mark = False

    async def begin_deletion(self, **kwargs):
        self.calls.append(("begin", kwargs))
        return self.progress

    async def load_deletion_snapshot(self, **kwargs):
        self.calls.append(("snapshot", kwargs))
        return self.snap

    async def list_deletion_resource_progress(self, **kwargs):
        self.calls.append(("list_progress", kwargs))
        return tuple(DeletionResourceProgress(t, k, True) for t, k in self.done)

    async def record_deletion_resource_completed(self, *, resource_type, resource_key, **kwargs):
        self.calls.append(("mark", (resource_type, resource_key)))
        if self.fail_mark:
            raise RuntimeError("progress unavailable")
        self.done.add((resource_type, resource_key))
        return DeletionResourceProgress(resource_type, resource_key, True)

    async def delete_csv_dataset_resource_atomic(self, *, dataset_id, **kwargs):
        self.calls.append(("csv", dataset_id))
        if self.fail_csv:
            raise RuntimeError("csv failed")
        self.done.add(("csv_dataset", dataset_id))
        return DeletionResourceProgress("csv_dataset", dataset_id, True)

    async def complete_deletion(self, **kwargs):
        self.calls.append(("complete", kwargs))
        if self.done != DocumentDeletionCoordinator._resource_keys(self.snap):
            raise AssertionError("completion attempted before every snapshot resource")
        self.progress = replace(self.progress, state="DELETED")
        return self.progress

    async def fail_deletion(self, **kwargs):
        self.calls.append(("fail", kwargs))
        return self.progress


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


def build(repo):
    vectors, objects = FakeVectorStore(), FakeObjectStore()
    return DocumentDeletionCoordinator(repository=repo, vector_store=vectors, object_store=objects), vectors, objects


@pytest.mark.asyncio
async def test_deletes_every_version_index_manifest_csv_dataset_then_objects():
    repo = FakeRepository()
    coordinator, vectors, objects = build(repo)
    result = await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert result.state == "DELETED"
    assert vectors.calls == [
        ("tenant-a", ("a1", "a2")), ("tenant-a", ("b1",)), ("tenant-a", ("c1",))
    ]
    assert [c[1] for c in repo.calls if c[0] == "csv"] == ["ds-1", "ds-2"]
    assert objects.calls == ["tenant-a/doc-a/v1.pdf", "tenant-a/doc-a/v2.pdf"]
    names = [c[0] for c in repo.calls]
    csv_positions = [i for i, name in enumerate(names) if name == "csv"]
    object_mark_positions = [
        i for i, call in enumerate(repo.calls)
        if call[0] == "mark" and call[1][0] == "object"
    ]
    assert max(csv_positions) < min(object_mark_positions)
    assert names.index("complete") > max(object_mark_positions)


@pytest.mark.asyncio
async def test_empty_manifest_fails_closed_before_vector_csv_or_object_deletion():
    snap = snapshot(versions=(DeletionVersionRecord("v1", "key", (
        DeletionManifestRecord("v1", "idx", ()),
    )),), csv_datasets=(DeletionCsvDatasetRecord("ds-1", "s1", "t1", "v1"),))
    repo = FakeRepository(snap)
    coordinator, vectors, objects = build(repo)
    with pytest.raises(InvalidDeletionSnapshot, match="no authoritative persisted chunk IDs"):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert vectors.calls == []
    assert not any(name == "csv" for name, _ in repo.calls)
    assert objects.calls == []
    assert not any(name == "complete" for name, _ in repo.calls)


@pytest.mark.asyncio
async def test_version_without_manifest_records_fails_closed_before_all_side_effects():
    snap = snapshot(
        versions=(DeletionVersionRecord("v1", "tenant-a/doc-a/v1.pdf", ()),),
        csv_datasets=(DeletionCsvDatasetRecord("ds-1", "s1", "t1", "v1"),),
    )
    repo = FakeRepository(snap)
    coordinator, vectors, objects = build(repo)

    with pytest.raises(InvalidDeletionSnapshot, match="no authoritative persisted manifests"):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")

    assert vectors.calls == []
    assert not any(name == "list_progress" for name, _ in repo.calls)
    assert not any(name == "csv" for name, _ in repo.calls)
    assert objects.calls == []
    assert not any(name == "complete" for name, _ in repo.calls)


@pytest.mark.asyncio
async def test_retry_skips_only_exact_completed_resources():
    repo = FakeRepository()
    repo.done.add(("vectors", "v1:idx-a"))
    coordinator, vectors, objects = build(repo)
    await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert ("tenant-a", ("a1", "a2")) not in vectors.calls
    assert len(vectors.calls) == 2
    assert len(objects.calls) == 2


@pytest.mark.asyncio
async def test_csv_failure_prevents_all_object_deletes_and_preserves_retry():
    repo = FakeRepository()
    repo.fail_csv = True
    coordinator, vectors, objects = build(repo)
    with pytest.raises(RuntimeError, match="csv failed"):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert objects.calls == []
    assert any(name == "fail" for name, _ in repo.calls)


@pytest.mark.asyncio
async def test_missing_version_or_object_identity_fails_before_external_effects():
    bad = snapshot(versions=(DeletionVersionRecord("", "", ()),), csv_datasets=())
    repo = FakeRepository(bad)
    coordinator, vectors, objects = build(repo)
    with pytest.raises(InvalidDeletionSnapshot):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert vectors.calls == [] and objects.calls == []


@pytest.mark.asyncio
async def test_progress_outside_snapshot_fails_closed():
    repo = FakeRepository()
    repo.done.add(("object", "tenant-a/other.pdf"))
    coordinator, vectors, objects = build(repo)
    with pytest.raises(InvalidDeletionSnapshot):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert vectors.calls == [] and objects.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changed",
    [
        {"tenant_id": "tenant-other"},
        {"doc_id": "doc-other"},
        {"operation_id": "op-other"},
    ],
)
async def test_snapshot_tenant_document_and_operation_mismatch_fail_closed(changed):
    repo = FakeRepository(replace(snapshot(), **changed))
    coordinator, vectors, objects = build(repo)
    with pytest.raises(InvalidDeletionSnapshot, match="identity mismatch"):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert vectors.calls == [] and objects.calls == []


@pytest.mark.asyncio
async def test_duplicate_version_index_manifest_identity_fails_closed():
    version = DeletionVersionRecord(
        "v1", "tenant-a/doc-a/v1.pdf",
        (
            DeletionManifestRecord("v1", "idx-a", ("a1",)),
            DeletionManifestRecord("v1", "idx-a", ("a2",)),
        ),
    )
    repo = FakeRepository(snapshot(versions=(version,), csv_datasets=()))
    coordinator, vectors, objects = build(repo)
    with pytest.raises(InvalidDeletionSnapshot, match="duplicate version/index manifest"):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert vectors.calls == [] and objects.calls == []


@pytest.mark.asyncio
async def test_duplicate_chunk_id_within_manifest_fails_closed():
    version = DeletionVersionRecord(
        "v1", "tenant-a/doc-a/v1.pdf",
        (DeletionManifestRecord("v1", "idx-a", ("same", "same")),),
    )
    repo = FakeRepository(snapshot(versions=(version,), csv_datasets=()))
    coordinator, vectors, objects = build(repo)
    with pytest.raises(InvalidDeletionSnapshot, match="duplicate or invalid chunk IDs"):
        await coordinator.delete(tenant=tenant(), doc_id="doc-a", idempotency_key="key-1")
    assert vectors.calls == [] and objects.calls == []
