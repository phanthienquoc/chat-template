"""Deterministic manifest DTO built from successfully indexed vector records.

Persistence is intentionally delegated to the shared rag-storage adapter. This
module contains no SQL or database connection code.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from rag_contracts.vector_record import VectorRecord


@dataclass(frozen=True, slots=True)
class ChunkManifest:
    """Complete immutable chunk-ID set for one tenant/document/version/index."""

    tenant_id: str
    doc_id: str
    doc_version_hash: str
    index_version: str
    chunk_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("tenant_id", "doc_id", "doc_version_hash", "index_version"):
            if not getattr(self, name):
                raise ValueError(f"{name} is required")
        if not self.chunk_ids:
            raise ValueError("chunk_ids must be non-empty")
        if any(not chunk_id for chunk_id in self.chunk_ids):
            raise ValueError("chunk_ids must not contain empty values")
        if len(set(self.chunk_ids)) != len(self.chunk_ids):
            raise ValueError("chunk_ids must be unique")
        if self.chunk_ids != tuple(sorted(self.chunk_ids)):
            raise ValueError("chunk_ids must use canonical sorted order")

    @classmethod
    def from_records(cls, records: Sequence[VectorRecord]) -> "ChunkManifest":
        """Build a canonical manifest and reject mixed-identity vector batches."""
        if not records:
            raise ValueError("records must be non-empty")

        first = records[0].metadata
        identity = (
            first.tenant_id,
            first.doc_id,
            first.doc_version_hash,
            first.index_version,
        )
        for record in records:
            metadata = record.metadata
            candidate = (
                metadata.tenant_id,
                metadata.doc_id,
                metadata.doc_version_hash,
                metadata.index_version,
            )
            if candidate != identity:
                raise ValueError("all vector records must share one manifest identity")

        chunk_ids = tuple(sorted(record.id for record in records))
        return cls(
            tenant_id=identity[0],
            doc_id=identity[1],
            doc_version_hash=identity[2],
            index_version=identity[3],
            chunk_ids=chunk_ids,
        )

    @property
    def repository_key(self) -> tuple[str, str, str, str]:
        """Exact composite identity used by DocumentRepository."""
        return (
            self.tenant_id,
            self.doc_id,
            self.doc_version_hash,
            self.index_version,
        )
