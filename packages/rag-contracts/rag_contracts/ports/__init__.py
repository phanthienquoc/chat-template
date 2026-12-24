"""Provider and infrastructure ports."""

from rag_contracts.ports.interfaces import (
    AclResolver,
    Cache,
    EmbeddingProvider,
    JobQueue,
    LlmProvider,
    ObjectStore,
    OcrProvider,
    RerankProvider,
    SqlStore,
    VectorStore,
)

__all__ = [
    "AclResolver", "Cache", "EmbeddingProvider", "JobQueue", "LlmProvider",
    "ObjectStore", "OcrProvider", "RerankProvider", "SqlStore", "VectorStore",
]

from rag_contracts.ports.document_repository import (
    ChunkManifestRecord,
    DocumentRepository,
    IngestCompletionResult,
)

__all__ += ["ChunkManifestRecord", "DocumentRepository", "IngestCompletionResult"]

from rag_contracts.ports.document_repository import (
    DeletionCsvDatasetRecord,
    DeletionManifestRecord,
    DeletionResourceProgress,
    DeletionResourceType,
    DeletionVersionRecord,
    DocumentDeletionSnapshot,
)

__all__ += [
    "DeletionCsvDatasetRecord", "DeletionManifestRecord", "DeletionResourceProgress",
    "DeletionResourceType", "DeletionVersionRecord", "DocumentDeletionSnapshot",
]

from rag_contracts.ports.document_repository import (
    CsvSchemaColumn,
    CsvSchemaSnapshot,
    CsvSchemaUnavailable,
    DocumentListing,
    DocumentVersionUnavailable,
)

__all__ += [
    "CsvSchemaColumn", "CsvSchemaSnapshot", "CsvSchemaUnavailable",
    "DocumentListing", "DocumentVersionUnavailable",
]
