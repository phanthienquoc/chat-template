"""Fast unit checks for the shared ingest-completion contract."""

from dataclasses import FrozenInstanceError

import pytest

from rag_contracts.ports.document_repository import (
    ChunkManifestRecord,
    IngestCompletionResult,
)
from rag_storage import PostgresDocumentRepository


def test_chunk_manifest_record_is_immutable_and_normalized_by_contract():
    record = ChunkManifestRecord(
        tenant_id="tenant-a",
        doc_id="doc-a",
        doc_version_hash="a" * 64,
        index_version="index-v2",
        chunk_ids=("chunk-1", "chunk-2"),
    )

    with pytest.raises(FrozenInstanceError):
        record.doc_id = "other"  # type: ignore[misc]

    result = IngestCompletionResult(manifest=record, already_completed=False)
    assert result.manifest is record
    assert result.already_completed is False


@pytest.mark.asyncio
async def test_complete_ingest_rejects_empty_identity_or_manifest_before_connecting():
    repository = PostgresDocumentRepository.from_dsn("postgresql://unused")

    with pytest.raises(ValueError, match="identities"):
        await repository.complete_ingest(
            "", "doc-a", "event-a", "a" * 64, "index-v1", ("chunk-1",)
        )

    with pytest.raises(ValueError, match="non-empty"):
        await repository.complete_ingest(
            "tenant-a", "doc-a", "event-a", "a" * 64, "index-v1", ()
        )

    with pytest.raises(ValueError, match="unique"):
        await repository.complete_ingest(
            "tenant-a", "doc-a", "event-a", "a" * 64, "index-v1",
            ("chunk-1", "chunk-1"),
        )


@pytest.mark.asyncio
async def test_manifest_listing_rejects_empty_document_before_connecting():
    repository = PostgresDocumentRepository.from_dsn("postgresql://unused")

    with pytest.raises(ValueError, match="doc_id"):
        await repository.list_chunk_manifests("tenant-a", "")


def test_chunk_manifest_record_copies_mutable_input_and_rejects_duplicate_ids():
    source = ["chunk-1"]
    record = ChunkManifestRecord("tenant-a", "doc-a", "a" * 64, "index-v1", source)
    source.append("late-mutation")
    assert record.chunk_ids == ("chunk-1",)

    with pytest.raises(ValueError, match="unique"):
        ChunkManifestRecord(
            "tenant-a", "doc-a", "a" * 64, "index-v1", ("chunk-1", "chunk-1")
        )
