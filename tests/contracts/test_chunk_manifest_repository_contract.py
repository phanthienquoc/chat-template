"""Contract surface for durable chunk-manifest completion."""

from dataclasses import FrozenInstanceError
from inspect import signature

import pytest

from rag_contracts.ports.document_repository import (
    ChunkManifestRecord,
    DocumentRepository,
    IngestCompletionResult,
)


def test_manifest_record_and_completion_result_are_frozen():
    manifest = ChunkManifestRecord("t", "d", "a" * 64, "index-v1", ("c1",))
    result = IngestCompletionResult(manifest=manifest, already_completed=True)

    with pytest.raises(FrozenInstanceError):
        manifest.chunk_ids = ("changed",)  # type: ignore[misc]
    assert result.manifest == manifest
    assert result.already_completed is True


def test_repository_contract_exposes_exact_manifest_lifecycle_signatures():
    listing = signature(DocumentRepository.list_chunk_manifests)
    completion = signature(DocumentRepository.complete_ingest)

    assert tuple(listing.parameters) == ("self", "tenant_id", "doc_id")
    assert tuple(completion.parameters) == (
        "self", "tenant_id", "doc_id", "event_id",
        "doc_version_hash", "index_version", "chunk_ids",
    )
    assert listing.return_annotation == "tuple[ChunkManifestRecord, ...]"
    assert completion.return_annotation == "IngestCompletionResult"
