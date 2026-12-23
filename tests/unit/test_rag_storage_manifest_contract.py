"""Protocol-level contract assertions for shared manifest persistence."""

from inspect import signature

import pytest

from rag_contracts.ports.document_repository import (
    ChunkManifestRecord,
    DocumentRepository,
    IngestCompletionResult,
)


def test_manifest_record_and_result_are_immutable_contract_values():
    source_ids = ["chunk-1"]
    manifest = ChunkManifestRecord("tenant-a", "doc-a", "a" * 64, "index-v1", source_ids)
    source_ids.append("mutated")
    result = IngestCompletionResult(manifest=manifest, already_completed=True)

    assert manifest.chunk_ids == ("chunk-1",)
    assert result.manifest is manifest
    assert result.already_completed is True
    with pytest.raises((AttributeError, TypeError)):
        manifest.doc_id = "other"  # type: ignore[misc]


def test_repository_port_exposes_the_approved_f3_4_signatures():
    listing = signature(DocumentRepository.list_chunk_manifests)
    completion = signature(DocumentRepository.complete_ingest)

    assert tuple(listing.parameters) == ("self", "tenant_id", "doc_id")
    assert tuple(completion.parameters) == (
        "self", "tenant_id", "doc_id", "event_id",
        "doc_version_hash", "index_version", "chunk_ids",
    )
    assert listing.return_annotation == "tuple[ChunkManifestRecord, ...]"
    assert completion.return_annotation == "IngestCompletionResult"
