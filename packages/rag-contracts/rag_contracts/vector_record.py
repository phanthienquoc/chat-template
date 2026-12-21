"""Canonical Pinecone record identity and ACL metadata."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import Field, model_validator

from rag_contracts.models import ContractModel


Visibility = Literal["private", "group", "org_public"]


class VectorMetadata(ContractModel):
    tenant_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    doc_version_hash: str = Field(min_length=1)
    source_type: Literal["pdf", "csv"]
    index_version: str = Field(min_length=1)
    visibility: Visibility
    owner_id: str = Field(min_length=1)
    allowed_users: tuple[str, ...] = ()
    allowed_groups: tuple[str, ...] = ()
    classification: str = "internal"
    acl_revision: int = Field(default=0, ge=0)
    page: int | None = Field(default=None, ge=1)
    row_id: str | None = None
    dataset: str | None = None
    file: str | None = None
    content: str | None = None
    section_title: str | None = None


class VectorRecord(ContractModel):
    id: str = Field(min_length=1)
    values: tuple[float, ...] = Field(min_length=1)
    sparse_indices: tuple[int, ...] = ()
    sparse_values: tuple[float, ...] = ()
    metadata: VectorMetadata

    @model_validator(mode="after")
    def validate_vector_values(self) -> "VectorRecord":
        if any(not math.isfinite(value) for value in self.values):
            raise ValueError("dense vector values must be finite numbers")
        if len(self.sparse_indices) != len(self.sparse_values):
            raise ValueError("sparse indices and values must have equal lengths")
        if any(index < 0 for index in self.sparse_indices):
            raise ValueError("sparse indices must be non-negative")
        if any(not math.isfinite(value) for value in self.sparse_values):
            raise ValueError("sparse vector values must be finite numbers")
        return self

    @classmethod
    def build_id(
        cls, doc_id: str, doc_version_hash: str, page: int, chunk_index: int
    ) -> str:
        if not doc_id or not doc_version_hash:
            raise ValueError("doc_id and doc_version_hash are required")
        if page < 1 or chunk_index < 0:
            raise ValueError("page must be >= 1 and chunk_index must be >= 0")
        return f"{doc_id}#{doc_version_hash}#p{page}#c{chunk_index}"
