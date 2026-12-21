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
    score: float = Field(ge=0.0, le=1.0)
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
