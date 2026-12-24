"""Versioned, bounded HTTP contracts for the internal MCP query API.

These models are shared by query-api and the MCP adapter. They intentionally
contain no tenant or principal fields: identity is derived from verified auth.
"""
from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field, StrictBool, StrictFloat, StrictInt, StrictStr, field_validator

from rag_contracts.models import Citation, ContractModel, McpSearchOutput

Identifier = Annotated[StrictStr, Field(min_length=1, max_length=128)]
BoundedText = Annotated[StrictStr, Field(min_length=1, max_length=20_000)]
JsonScalar = StrictStr | StrictInt | StrictFloat | StrictBool | None


class PdfSearchRequest(ContractModel):
    query: BoundedText
    doc_ids: tuple[Identifier, ...] | None = Field(default=None, max_length=100)
    section: Annotated[StrictStr, Field(max_length=256)] | None = None
    top_k: StrictInt = Field(default=5, ge=1, le=50)


class CsvSemanticQueryRequest(ContractModel):
    query: BoundedText
    dataset_id: Identifier | None = None
    filters: dict[Annotated[StrictStr, Field(min_length=1, max_length=128)], JsonScalar] = Field(
        default_factory=dict, max_length=32
    )
    top_k: StrictInt = Field(default=5, ge=1, le=50)

    @field_validator("filters")
    @classmethod
    def bound_filter_values(cls, value: dict[str, JsonScalar]) -> dict[str, JsonScalar]:
        for item in value.values():
            if isinstance(item, str) and len(item) > 1024:
                raise ValueError("filter string values must not exceed 1024 characters")
            if isinstance(item, float) and not math.isfinite(item):
                raise ValueError("filter float values must be finite JSON numbers")
        return value


class CsvSqlQueryRequest(ContractModel):
    dataset_id: Identifier
    intent_or_sql: BoundedText


class CsvSqlQueryResponse(ContractModel):
    result_text: Annotated[StrictStr, Field(max_length=50_000)]
    citations: tuple[Citation, ...] = Field(default=(), max_length=200)
    truncated: StrictBool = False


class AccessibleSource(ContractModel):
    source_id: Identifier
    source_type: Literal["pdf", "csv"]
    display_name: Annotated[StrictStr, Field(min_length=1, max_length=255)]
    status: Annotated[StrictStr, Field(min_length=1, max_length=64)]


class AccessibleSourcesResponse(ContractModel):
    sources: tuple[AccessibleSource, ...] = Field(max_length=500)
    truncated: StrictBool = False


class DocumentMetadataResponse(ContractModel):
    doc_id: Identifier
    filename: Annotated[StrictStr, Field(min_length=1, max_length=255)]
    content_type: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    status: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    page_count: StrictInt | None = Field(default=None, ge=0)
    version_hash: Annotated[StrictStr, Field(max_length=128)] | None = None


class DocumentPageResponse(ContractModel):
    doc_id: Identifier
    page_number: StrictInt = Field(ge=1)
    content_markdown: Annotated[StrictStr, Field(max_length=50_000)]
    truncated: StrictBool = False


class CsvColumn(ContractModel):
    name: Annotated[StrictStr, Field(min_length=1, max_length=128)]
    data_type: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    nullable: StrictBool
    masked: StrictBool


class CsvSchemaResponse(ContractModel):
    dataset_id: Identifier
    columns: tuple[CsvColumn, ...] = Field(max_length=256)
    truncated: StrictBool = False


class DownstreamError(ContractModel):
    code: Literal[
        "UNAUTHENTICATED", "FORBIDDEN", "NOT_FOUND", "INVALID_ARGUMENT",
        "CONFLICT", "RATE_LIMITED", "UNAVAILABLE", "INTERNAL",
    ]
    message: Annotated[StrictStr, Field(max_length=512)]
    retryable: StrictBool
    request_id: Annotated[StrictStr, Field(max_length=128)] | None = None


__all__ = [
    "AccessibleSource", "AccessibleSourcesResponse", "CsvColumn",
    "CsvSchemaResponse", "CsvSemanticQueryRequest", "CsvSqlQueryRequest",
    "CsvSqlQueryResponse", "DocumentMetadataResponse", "DocumentPageResponse",
    "DownstreamError", "McpSearchOutput", "PdfSearchRequest",
]
