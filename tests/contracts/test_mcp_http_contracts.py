from __future__ import annotations

import pytest
from pydantic import ValidationError

from rag_contracts.mcp_http import (
    AccessibleSource, AccessibleSourcesResponse, CsvColumn, CsvSchemaResponse,
    CsvSemanticQueryRequest, CsvSqlQueryRequest, CsvSqlQueryResponse,
    DocumentMetadataResponse, DocumentPageResponse, DownstreamError, PdfSearchRequest,
)


def test_pdf_search_request_is_strict_and_bounded() -> None:
    request = PdfSearchRequest(query="revenue", doc_ids=("doc_1",), top_k=10)
    assert request.doc_ids == ("doc_1",)
    with pytest.raises(ValidationError):
        PdfSearchRequest(query="x", tenant_id="tenant-untrusted")
    with pytest.raises(ValidationError):
        PdfSearchRequest(query="x", top_k=True)
    with pytest.raises(ValidationError):
        PdfSearchRequest(query="x", doc_ids=tuple(f"doc_{i}" for i in range(101)))


def test_csv_semantic_filters_allow_only_bounded_json_scalars() -> None:
    request = CsvSemanticQueryRequest(query="total", filters={"region": "north", "active": True})
    assert request.filters["region"] == "north"
    with pytest.raises(ValidationError):
        CsvSemanticQueryRequest(query="total", filters={"nested": {"unsafe": True}})
    with pytest.raises(ValidationError):
        CsvSemanticQueryRequest(query="total", filters={"long": "x" * 1025})
    with pytest.raises(ValidationError):
        CsvSemanticQueryRequest(query="total", filters={f"k{i}": i for i in range(33)})


@pytest.mark.parametrize("non_finite", [float("nan"), float("inf"), float("-inf")])
def test_csv_semantic_filters_reject_non_finite_json_numbers(non_finite: float) -> None:
    with pytest.raises(ValidationError):
        CsvSemanticQueryRequest(query="total", filters={"amount": non_finite})


def test_csv_sql_request_rejects_unbounded_or_extra_fields() -> None:
    assert CsvSqlQueryRequest(dataset_id="ds_1", intent_or_sql="sum sales")
    with pytest.raises(ValidationError):
        CsvSqlQueryRequest(dataset_id="ds_1", intent_or_sql="x", tenant_id="tenant")
    with pytest.raises(ValidationError):
        CsvSqlQueryRequest(dataset_id="ds_1", intent_or_sql="x" * 20_001)


def test_source_and_schema_responses_enforce_collection_bounds() -> None:
    source = AccessibleSource(source_id="doc_1", source_type="pdf", display_name="Report.pdf", status="INDEXED")
    assert AccessibleSourcesResponse(sources=(source,))
    with pytest.raises(ValidationError):
        AccessibleSourcesResponse(sources=tuple(source for _ in range(501)))
    column = CsvColumn(name="revenue", data_type="numeric", nullable=False, masked=False)
    assert CsvSchemaResponse(dataset_id="ds_1", columns=(column,))
    with pytest.raises(ValidationError):
        CsvSchemaResponse(dataset_id="ds_1", columns=tuple(column for _ in range(257)))


def test_metadata_and_page_responses_exclude_extra_internal_fields() -> None:
    assert DocumentMetadataResponse(doc_id="doc_1", filename="report.pdf", content_type="application/pdf", status="INDEXED", page_count=10, version_hash="a" * 64)
    with pytest.raises(ValidationError):
        DocumentMetadataResponse(doc_id="doc_1", filename="report.pdf", content_type="application/pdf", status="INDEXED", object_key="tenant/private/path")
    assert DocumentPageResponse(doc_id="doc_1", page_number=1, content_markdown="# Summary", truncated=False)
    with pytest.raises(ValidationError):
        DocumentPageResponse(doc_id="doc_1", page_number=0, content_markdown="")


def test_csv_sql_response_and_common_error_are_bounded() -> None:
    assert CsvSqlQueryResponse(result_text="done", citations=(), truncated=False)
    with pytest.raises(ValidationError):
        CsvSqlQueryResponse(result_text="x" * 50_001)
    assert DownstreamError(code="UNAVAILABLE", message="Service unavailable", retryable=True, request_id="req_1")
    with pytest.raises(ValidationError):
        DownstreamError(code="UNAVAILABLE", message="x" * 513, retryable=True)
