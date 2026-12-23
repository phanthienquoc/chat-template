"""Validated queue messages and ingestion lifecycle states."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from rag_contracts.models import ContractModel


class IngestStatus(StrEnum):
    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PARSING = "PARSING"
    CHUNKING = "CHUNKING"
    EMBEDDING = "EMBEDDING"
    INDEXED = "INDEXED"
    RETRY_SCHEDULED = "RETRY_SCHEDULED"
    FAILED = "FAILED"
    DELETING = "DELETING"
    DELETED = "DELETED"


class SourceType(StrEnum):
    PDF = "pdf"
    CSV = "csv"


class IngestJob(ContractModel):
    event_id: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    source_type: SourceType
    s3_uri: str = Field(pattern=r"^s3://[^/]+/.+")
    schema_version: str = Field(min_length=1)
    acl_version: int = Field(ge=0)
    attempt: int = Field(default=1, ge=1)
    # New jobs carry immutable routing identity; optional only for legacy queued payloads.
    doc_version_hash: str | None = Field(default=None, min_length=1)
    index_version: str | None = Field(default=None, min_length=1)
