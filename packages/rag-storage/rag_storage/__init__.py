"""Shared durable storage adapters and their public completion records."""

from rag_contracts.ports.document_repository import (
    ChunkManifestRecord,
    IngestCompletionResult,
)
from rag_storage.postgres_repository import PostgresDocumentRepository

__all__ = [
    "ChunkManifestRecord",
    "IngestCompletionResult",
    "PostgresDocumentRepository",
]
