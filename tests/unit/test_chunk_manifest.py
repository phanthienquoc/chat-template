from dataclasses import replace

import pytest

from rag_contracts.vector_record import VectorMetadata, VectorRecord
from rag_ingest_worker.manifest import ChunkManifest


def record(
    chunk_id: str,
    *,
    tenant_id: str = "tenant-a",
    doc_id: str = "doc-a",
    version: str = "0123456789abcdef",
    index: str = "index-v2",
) -> VectorRecord:
    return VectorRecord(
        id=chunk_id,
        values=(0.1, 0.2),
        metadata=VectorMetadata(
            tenant_id=tenant_id,
            doc_id=doc_id,
            doc_version_hash=version,
            source_type="pdf",
            index_version=index,
            visibility="private",
            owner_id="user-a",
        ),
    )


def test_manifest_uses_complete_identity_and_canonical_chunk_order():
    manifest = ChunkManifest.from_records([record("chunk-b"), record("chunk-a")])

    assert manifest.repository_key == (
        "tenant-a",
        "doc-a",
        "0123456789abcdef",
        "index-v2",
    )
    assert manifest.chunk_ids == ("chunk-a", "chunk-b")


def test_manifest_rejects_mixed_tenant_or_document_version_identity():
    with pytest.raises(ValueError, match="one manifest identity"):
        ChunkManifest.from_records(
            [record("chunk-a"), record("chunk-b", tenant_id="tenant-b")]
        )

    with pytest.raises(ValueError, match="one manifest identity"):
        ChunkManifest.from_records(
            [record("chunk-a"), record("chunk-b", version="different-version")]
        )


def test_manifest_rejects_empty_and_duplicate_record_sets():
    with pytest.raises(ValueError, match="records must be non-empty"):
        ChunkManifest.from_records([])

    with pytest.raises(ValueError, match="chunk_ids must be unique"):
        ChunkManifest.from_records([record("chunk-a"), record("chunk-a")])


@pytest.mark.parametrize(
    ("chunk_ids", "message"),
    [
        ((), "chunk_ids must be non-empty"),
        (("",), "chunk_ids must not contain empty values"),
        (("chunk-b", "chunk-a"), "canonical sorted order"),
        (("chunk-a", "chunk-a"), "chunk_ids must be unique"),
    ],
)
def test_manifest_constructor_rejects_noncanonical_or_incomplete_ids(chunk_ids, message):
    with pytest.raises(ValueError, match=message):
        ChunkManifest(
            tenant_id="tenant-a",
            doc_id="doc-a",
            doc_version_hash="0123456789abcdef",
            index_version="index-v2",
            chunk_ids=chunk_ids,
        )


def test_manifest_requires_all_composite_key_fields():
    with pytest.raises(ValueError, match="index_version is required"):
        ChunkManifest(
            tenant_id="tenant-a",
            doc_id="doc-a",
            doc_version_hash="0123456789abcdef",
            index_version="",
            chunk_ids=("chunk-a",),
        )
