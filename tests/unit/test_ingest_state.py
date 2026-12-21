import pytest

from rag_contracts.events import IngestStatus
from rag_ingest_worker.state import retry_delay_seconds, transition


def test_valid_ingestion_state_progression():
    current = IngestStatus.QUEUED
    for target in (
        IngestStatus.PARSING,
        IngestStatus.CHUNKING,
        IngestStatus.EMBEDDING,
        IngestStatus.INDEXED,
    ):
        current = transition(current, target)
    assert current is IngestStatus.INDEXED


def test_invalid_ingestion_transition_is_rejected():
    with pytest.raises(ValueError, match="invalid ingestion transition"):
        transition(IngestStatus.QUEUED, IngestStatus.INDEXED)


def test_failed_job_can_be_manually_replayed():
    assert transition(IngestStatus.FAILED, IngestStatus.QUEUED) is IngestStatus.QUEUED


def test_retry_delay_is_exponential_and_capped():
    assert retry_delay_seconds(1, jitter_ratio=0, random_value=0.5) == 1
    assert retry_delay_seconds(3, jitter_ratio=0, random_value=0.5) == 4
    assert retry_delay_seconds(20, jitter_ratio=0, random_value=0.5) == 300


def test_retry_delay_rejects_invalid_attempt():
    with pytest.raises(ValueError):
        retry_delay_seconds(0)
