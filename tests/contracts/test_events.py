import pytest
from pydantic import ValidationError

from rag_contracts.events import IngestJob, IngestStatus, SourceType


def valid_job(**overrides):
    values = {
        "event_id": "evt_123",
        "idempotency_key": "tenant-a:doc-a:hash:v1",
        "tenant_id": "tenant-a",
        "doc_id": "doc-a",
        "source_type": SourceType.PDF,
        "s3_uri": "s3://raw/tenant-a/doc-a.pdf",
        "schema_version": "v1",
        "acl_version": 0,
        "attempt": 1,
    }
    values.update(overrides)
    return values


def test_ingest_job_accepts_valid_event():
    job = IngestJob.model_validate(valid_job())
    assert job.source_type is SourceType.PDF
    assert job.attempt == 1


@pytest.mark.parametrize("field,value", [
    ("tenant_id", ""), ("doc_id", ""), ("s3_uri", "https://example.com/file.pdf"),
    ("acl_version", -1), ("attempt", 0),
])
def test_ingest_job_rejects_invalid_boundary_values(field, value):
    with pytest.raises(ValidationError):
        IngestJob.model_validate(valid_job(**{field: value}))


def test_ingest_job_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        IngestJob.model_validate(valid_job(untrusted_tenant="other"))


def test_ingest_status_contains_expected_lifecycle():
    assert IngestStatus.QUEUED.value == "QUEUED"
    assert IngestStatus.INDEXED.value == "INDEXED"
    assert IngestStatus.DELETED.value == "DELETED"
