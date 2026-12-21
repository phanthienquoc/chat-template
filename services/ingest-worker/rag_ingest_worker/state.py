"""Ingestion lifecycle transition rules and bounded retry backoff."""

from __future__ import annotations

from rag_contracts.events import IngestStatus


_ALLOWED_TRANSITIONS: dict[IngestStatus, frozenset[IngestStatus]] = {
    IngestStatus.UPLOADED: frozenset({IngestStatus.QUEUED, IngestStatus.FAILED, IngestStatus.DELETING}),
    IngestStatus.QUEUED: frozenset({IngestStatus.PARSING, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}),
    IngestStatus.PARSING: frozenset({IngestStatus.CHUNKING, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}),
    IngestStatus.CHUNKING: frozenset({IngestStatus.EMBEDDING, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}),
    IngestStatus.EMBEDDING: frozenset({IngestStatus.INDEXED, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}),
    IngestStatus.RETRY_SCHEDULED: frozenset({IngestStatus.QUEUED, IngestStatus.FAILED}),
    IngestStatus.INDEXED: frozenset({IngestStatus.DELETING}),
    IngestStatus.FAILED: frozenset({IngestStatus.QUEUED, IngestStatus.DELETING}),
    IngestStatus.DELETING: frozenset({IngestStatus.DELETED, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}),
    IngestStatus.DELETED: frozenset(),
}


def transition(current: IngestStatus, target: IngestStatus) -> IngestStatus:
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"invalid ingestion transition: {current.value} -> {target.value}")
    return target


def retry_delay_seconds(
    attempt: int,
    *,
    base_seconds: float = 1.0,
    max_seconds: float = 300.0,
    jitter_ratio: float = 0.2,
    random_value: float = 0.5,
) -> float:
    if attempt < 1:
        raise ValueError("attempt must be positive")
    if base_seconds <= 0 or max_seconds < base_seconds:
        raise ValueError("retry delay bounds are invalid")
    if not 0 <= jitter_ratio <= 1 or not 0 <= random_value <= 1:
        raise ValueError("jitter parameters must be between 0 and 1")
    exponential = min(max_seconds, base_seconds * (2 ** (attempt - 1)))
    multiplier = 1 - jitter_ratio + (2 * jitter_ratio * random_value)
    return min(max_seconds, exponential * multiplier)
