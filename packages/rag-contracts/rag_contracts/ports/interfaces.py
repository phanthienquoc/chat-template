"""Hexagonal ports. Implementations must preserve these async contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol, Sequence

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob
from rag_contracts.models import DocumentIngestContext
from rag_contracts.vector_record import VectorRecord


@dataclass(frozen=True, slots=True)
class LlmResult:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True, slots=True)
class Embedding:
    values: tuple[float, ...]
    sparse_indices: tuple[int, ...] = ()
    sparse_values: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class RankedDocument:
    index: int
    score: float


@dataclass(frozen=True, slots=True)
class OcrPage:
    page_number: int
    markdown: str


@dataclass(frozen=True, slots=True)
class ObjectInfo:
    size_bytes: int
    checksum_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class AclSnapshot:
    groups: frozenset[str]
    acl_version: int


class LlmProvider(Protocol):
    async def generate(
        self, prompt: str, *, system_prompt: str | None = None,
        temperature: float = 0.0, max_tokens: int = 2048,
    ) -> LlmResult: ...


class EmbeddingProvider(Protocol):
    async def embed(
        self, texts: Sequence[str], *, input_type: Literal["query", "passage"] = "query"
    ) -> list[Embedding]: ...


class RerankProvider(Protocol):
    async def rerank(
        self, query: str, documents: Sequence[str], *, top_n: int
    ) -> list[RankedDocument]: ...


class OcrProvider(Protocol):
    async def extract(self, content: bytes, *, content_type: str) -> list[OcrPage]: ...


class VectorStore(Protocol):
    async def upsert(self, namespace: str, records: Sequence[VectorRecord]) -> None: ...
    async def query(
        self, namespace: str, vector: Sequence[float], *, top_k: int,
        metadata_filter: dict[str, Any] | None = None,
        sparse_indices: Sequence[int] = (),
        sparse_values: Sequence[float] = (),
        hybrid_alpha: float = 0.7,
    ) -> list[dict[str, Any]]: ...
    async def update_metadata(
        self, namespace: str, ids: Sequence[str], metadata: dict[str, Any]
    ) -> None: ...
    async def delete(self, namespace: str, ids: Sequence[str]) -> None: ...


class SqlStore(Protocol):
    async def fetch_readonly(
        self, statement: str, parameters: dict[str, Any], *, tenant: TenantContext,
        allowed_datasets: frozenset[str], allowed_tables: frozenset[str],
        max_rows: int = 200,
    ) -> list[dict[str, Any]]: ...


class ObjectStore(Protocol):
    async def create_upload_url(
        self, key: str, *, content_type: str, content_length: int,
        checksum_sha256: str, expires_in: int = 900,
    ) -> str: ...
    async def head(self, key: str) -> ObjectInfo: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...


class JobQueue(Protocol):
    async def publish(self, job: IngestJob) -> None: ...
    async def receive(self, *, max_messages: int = 10) -> list[IngestJob]: ...
    async def acknowledge(self, event_id: str) -> None: ...


class Cache(Protocol):
    async def get(self, key: str) -> bytes | None: ...
    async def set(self, key: str, value: bytes, *, ttl_seconds: int) -> None: ...
    async def delete(self, key: str) -> None: ...


class TenantConfigStore(Protocol):
    async def get_active_index(self, tenant_id: str) -> str: ...


class AclResolver(Protocol):
    async def resolve(self, tenant_id: str, principal_id: str) -> AclSnapshot: ...
    async def can_access(
        self, tenant_id: str, principal_id: str, doc_id: str
    ) -> bool: ...



class DocumentRepository(Protocol):
    """Durable tenant-scoped document, version and ACL persistence."""

    async def create_document_version(
        self, *, tenant_id: str, doc_id: str, owner_id: str, filename: str,
        source_type: str, object_key: str, version_hash: str, size_bytes: int,
    ) -> None: ...

    async def update_acl(
        self, *, tenant_id: str, doc_id: str, principal_id: str,
        is_admin: bool, visibility: str, allowed_users: Sequence[str],
        allowed_groups: Sequence[str], classification: str,
    ) -> tuple[int, int]: ...

    async def get_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None: ...

    async def get_ingest_context(
        self, tenant_id: str, doc_id: str
    ) -> DocumentIngestContext: ...

    async def get_status(self, tenant_id: str, doc_id: str) -> str: ...

    async def get_acl_version(self, tenant_id: str) -> int: ...

    async def can_access(
        self, tenant_id: str, principal_id: str, doc_id: str,
        groups: Sequence[str] = (),
    ) -> bool: ...
