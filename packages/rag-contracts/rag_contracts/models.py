"""Shared value objects used at service and provider boundaries."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Citation(ContractModel):
    doc_id: str = Field(min_length=1)
    file: str = Field(min_length=1)
    page: int | None = Field(default=None, ge=1)
    dataset: str | None = None
    row_id: str | None = None

    @field_validator("row_id")
    @classmethod
    def require_csv_reference(cls, value: str | None, info: Any) -> str | None:
        dataset = info.data.get("dataset")
        if value is not None and not dataset:
            raise ValueError("row_id requires dataset")
        return value


class RetrievedItem(ContractModel):
    citation: Citation
    score: float
    content: str = Field(min_length=1)


class McpSearchOutput(ContractModel):
    index_version: str = Field(min_length=1)
    truncated: bool = False
    items: tuple[RetrievedItem, ...] = ()


class QueryRequest(ContractModel):
    query: str = Field(min_length=1, max_length=20_000)
    top_k: int = Field(default=5, ge=1, le=50)
    filters: dict[str, Any] = Field(default_factory=dict)


class UploadRequest(ContractModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: Literal["application/pdf", "text/csv", "application/csv"]
    size_bytes: int = Field(gt=0, le=100 * 1024 * 1024)
    checksum_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class UploadUrl(ContractModel):
    document_id: str = Field(min_length=1)
    upload_url: HttpUrl
    object_key: str = Field(min_length=1)
    expires_in_seconds: int = Field(gt=0, le=3600)
    required_headers: dict[str, str] = Field(default_factory=dict)


class AclUpdate(ContractModel):
    visibility: Literal["private", "group", "org_public"] = "private"
    allowed_users: tuple[str, ...] = ()
    allowed_groups: tuple[str, ...] = ()
    classification: str = Field(default="internal", min_length=1, max_length=64)


class DocumentIngestContext(ContractModel):
    tenant_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    owner_id: str = Field(min_length=1)
    filename: str = Field(min_length=1)
    object_key: str = Field(min_length=1)
    doc_version_hash: str = Field(min_length=1)
    source_type: Literal["pdf", "csv"]
    visibility: Literal["private", "group", "org_public"]
    allowed_users: tuple[str, ...] = ()
    allowed_groups: tuple[str, ...] = ()
    classification: str = "internal"
    index_version: str = "v1"
    acl_revision: int = Field(default=0, ge=0)
