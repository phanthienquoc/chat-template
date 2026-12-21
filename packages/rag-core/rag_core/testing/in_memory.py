"""In-memory port implementations; no network or cloud access."""

from __future__ import annotations

import hashlib
from collections import deque
from typing import Any, Sequence

from rag_contracts.events import IngestJob
from rag_contracts.ports.interfaces import AclSnapshot, ObjectInfo
from rag_contracts.vector_record import VectorMetadata, VectorRecord


class InMemoryCache:
    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}

    async def get(self, key: str) -> bytes | None:
        return self.values.get(key)

    async def set(self, key: str, value: bytes, *, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self.values[key] = value

    async def delete(self, key: str) -> None:
        self.values.pop(key, None)


class InMemoryJobQueue:
    def __init__(self) -> None:
        self._pending: deque[IngestJob] = deque()
        self._acknowledged: set[str] = set()

    async def publish(self, job: IngestJob) -> None:
        if job.event_id in self._acknowledged or any(
            item.event_id == job.event_id for item in self._pending
        ):
            return
        self._pending.append(job)

    async def receive(self, *, max_messages: int = 10) -> list[IngestJob]:
        if max_messages < 1:
            raise ValueError("max_messages must be positive")
        return [self._pending.popleft() for _ in range(min(max_messages, len(self._pending)))]

    async def acknowledge(self, event_id: str) -> None:
        self._acknowledged.add(event_id)


def _matches_filter(metadata: dict[str, Any], filters: dict[str, Any]) -> bool:
    for key, expected in filters.items():
        if key == "$and":
            if not isinstance(expected, list) or not all(
                _matches_filter(metadata, item) for item in expected
            ):
                return False
            continue
        if key == "$or":
            if not isinstance(expected, list) or not any(
                _matches_filter(metadata, item) for item in expected
            ):
                return False
            continue
        actual = metadata.get(key)
        if isinstance(expected, dict):
            if "$eq" in expected and actual != expected["$eq"]:
                return False
            if "$in" in expected:
                choices = expected["$in"]
                if not isinstance(choices, list):
                    return False
                if isinstance(actual, (list, tuple, set)):
                    if not set(actual).intersection(choices):
                        return False
                elif actual not in choices:
                    return False
        elif actual != expected:
            return False
    return True


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, VectorRecord]] = {}
        self.last_sparse_indices: tuple[int, ...] = ()
        self.last_sparse_values: tuple[float, ...] = ()

    async def upsert(self, namespace: str, records: Sequence[VectorRecord]) -> None:
        bucket = self.records.setdefault(namespace, {})
        for record in records:
            bucket[record.id] = record

    async def query(
        self, namespace: str, vector: Sequence[float], *, top_k: int,
        metadata_filter: dict[str, Any] | None = None,
        sparse_indices: Sequence[int] = (),
        sparse_values: Sequence[float] = (),
        hybrid_alpha: float = 0.7,
    ) -> list[dict[str, Any]]:
        if top_k < 1:
            raise ValueError("top_k must be positive")
        if not 0.0 <= hybrid_alpha <= 1.0:
            raise ValueError("hybrid_alpha must be between 0 and 1")
        if len(sparse_indices) != len(sparse_values):
            raise ValueError("sparse indices and values must have equal lengths")
        candidates = self.records.get(namespace, {}).values()
        matches = []
        for record in candidates:
            metadata = record.metadata.model_dump(mode="json")
            if metadata_filter and not _matches_filter(metadata, metadata_filter):
                continue
            if len(record.values) != len(vector):
                continue
            record_norm = sum(value * value for value in record.values) ** 0.5
            query_norm = sum(value * value for value in vector) ** 0.5
            if record_norm == 0 or query_norm == 0:
                continue
            dense_score = sum(
                a * b for a, b in zip(record.values, vector, strict=True)
            ) / (record_norm * query_norm)
            query_sparse = dict(zip(sparse_indices, sparse_values, strict=True))
            record_sparse = dict(zip(record.sparse_indices, record.sparse_values, strict=True))
            sparse_score = sum(
                value * record_sparse.get(index, 0.0)
                for index, value in query_sparse.items()
            )
            effective_alpha = hybrid_alpha if query_sparse else 1.0
            score = effective_alpha * dense_score + (1.0 - effective_alpha) * sparse_score
            matches.append({"id": record.id, "score": score, "metadata": metadata})
        return sorted(matches, key=lambda item: item["score"], reverse=True)[:top_k]

    async def update_metadata(
        self, namespace: str, ids: Sequence[str], metadata: dict[str, Any]
    ) -> None:
        allowed_fields = {
            "visibility", "owner_id", "allowed_users", "allowed_groups",
            "classification", "acl_revision",
        }
        if set(metadata) - allowed_fields:
            raise ValueError("metadata patch contains unsupported fields")
        bucket = self.records.get(namespace, {})
        for record_id in ids:
            record = bucket.get(record_id)
            if record is None:
                continue
            current = record.metadata.model_dump(mode="python")
            current.update(metadata)
            updated = VectorMetadata.model_validate(current)
            bucket[record_id] = record.model_copy(update={"metadata": updated})

    async def delete(self, namespace: str, ids: Sequence[str]) -> None:
        bucket = self.records.get(namespace, {})
        for record_id in ids:
            bucket.pop(record_id, None)


class InMemoryAclResolver:
    def __init__(self) -> None:
        self.snapshots: dict[tuple[str, str], AclSnapshot] = {}
        self.document_permissions: dict[tuple[str, str, str], bool] = {}

    async def resolve(self, tenant_id: str, principal_id: str) -> AclSnapshot:
        return self.snapshots.get((tenant_id, principal_id), AclSnapshot(frozenset(), 0))

    async def can_access(self, tenant_id: str, principal_id: str, doc_id: str) -> bool:
        return self.document_permissions.get((tenant_id, principal_id, doc_id), False)


class InMemoryObjectStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def create_upload_url(
        self, key: str, *, content_type: str, content_length: int,
        checksum_sha256: str, expires_in: int = 900,
    ) -> str:
        if content_length < 1:
            raise ValueError("content_length must be positive")
        if expires_in < 1 or expires_in > 3600:
            raise ValueError("expires_in must be between 1 and 3600")
        if len(checksum_sha256) != 64:
            raise ValueError("checksum_sha256 must be a SHA-256 hex digest")
        return (
            f"https://objects.invalid/upload/{key}?content_type={content_type}"
            f"&content_length={content_length}&sha256={checksum_sha256}"
        )

    async def head(self, key: str) -> ObjectInfo:
        content = self.objects[key]
        return ObjectInfo(
            size_bytes=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
        )

    async def get(self, key: str) -> bytes:
        return self.objects[key]

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)
