"""Pinecone vector database REST adapter."""

from __future__ import annotations

import math
from typing import Any, Sequence

import httpx

from rag_contracts.ports.errors import ProviderUnavailable
from rag_contracts.vector_record import VectorRecord
from rag_clients.providers.http_utils import map_transport_error, raise_provider_error


class PineconeVectorStore:
    def __init__(
        self,
        *,
        api_key: str,
        index_host: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("PINECONE_API_KEY is required")
        if not index_host.startswith(("https://", "http://")):
            raise ValueError("Pinecone index host must be an absolute HTTP(S) URL")
        self.api_key = api_key
        self.base_url = index_host.rstrip("/")
        self.client = client or httpx.AsyncClient(timeout=30.0)

    @property
    def _headers(self) -> dict[str, str]:
        return {"Api-Key": self.api_key, "Content-Type": "application/json"}

    async def upsert(self, namespace: str, records: Sequence[VectorRecord]) -> None:
        if not namespace:
            raise ValueError("namespace is required")
        if not records:
            return
        vectors: list[dict[str, Any]] = []
        for record in records:
            metadata = record.metadata.model_dump(mode="json", exclude_none=True)
            dense_norm = math.sqrt(sum(value * value for value in record.values))
            if dense_norm == 0:
                raise ValueError("dense vectors must not be zero")
            vector: dict[str, Any] = {
                "id": record.id,
                "values": [value / dense_norm for value in record.values],
                "metadata": metadata,
            }
            if record.sparse_indices or record.sparse_values:
                if len(record.sparse_indices) != len(record.sparse_values):
                    raise ValueError("sparse indices and values must have equal lengths")
                vector["sparseValues"] = {
                    "indices": list(record.sparse_indices),
                    "values": list(record.sparse_values),
                }
            vectors.append(vector)
        try:
            response = await self.client.post(
                f"{self.base_url}/vectors/upsert",
                headers=self._headers,
                json={"namespace": namespace, "vectors": vectors},
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)

    async def query(
        self,
        namespace: str,
        vector: Sequence[float],
        *,
        top_k: int,
        metadata_filter: dict[str, Any] | None = None,
        sparse_indices: Sequence[int] = (),
        sparse_values: Sequence[float] = (),
        hybrid_alpha: float = 0.7,
    ) -> list[dict[str, Any]]:
        if not namespace:
            raise ValueError("namespace is required")
        if not vector:
            raise ValueError("query vector must not be empty")
        if any(not math.isfinite(value) for value in vector):
            raise ValueError("query vector values must be finite numbers")
        if not 1 <= top_k <= 50:
            raise ValueError("top_k must be between 1 and 50")
        if not 0.0 <= hybrid_alpha <= 1.0:
            raise ValueError("hybrid_alpha must be between 0 and 1")
        if len(sparse_indices) != len(sparse_values):
            raise ValueError("sparse indices and values must have equal lengths")
        if any(index < 0 for index in sparse_indices):
            raise ValueError("sparse indices must be non-negative")
        if any(not math.isfinite(value) for value in sparse_values):
            raise ValueError("sparse values must be finite numbers")
        dense_norm = math.sqrt(sum(value * value for value in vector))
        if dense_norm == 0:
            raise ValueError("query vector must not be zero")
        effective_alpha = hybrid_alpha if sparse_indices else 1.0
        payload: dict[str, Any] = {
            "namespace": namespace,
            "vector": [value / dense_norm * effective_alpha for value in vector],
            "topK": top_k,
            "includeMetadata": True,
        }
        if metadata_filter:
            payload["filter"] = metadata_filter
        if sparse_indices:
            payload["sparseVector"] = {
                "indices": list(sparse_indices),
                "values": [value * (1.0 - effective_alpha) for value in sparse_values],
            }
        try:
            response = await self.client.post(
                f"{self.base_url}/query",
                headers=self._headers,
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
        matches = response.json().get("matches", [])
        return [
            {
                "id": match["id"],
                "score": float(match.get("score", 0.0)),
                "metadata": match.get("metadata", {}),
            }
            for match in matches
        ]

    async def update_metadata(
        self, namespace: str, ids: Sequence[str], metadata: dict[str, Any]
    ) -> None:
        """Patch allowlisted ACL metadata for known chunk IDs."""
        if not namespace:
            raise ValueError("namespace is required")
        if not ids:
            return
        if not metadata:
            raise ValueError("metadata patch must not be empty")
        allowed_fields = {
            "visibility", "owner_id", "allowed_users", "allowed_groups",
            "classification", "acl_revision",
        }
        unknown_fields = set(metadata) - allowed_fields
        if unknown_fields:
            raise ValueError(
                f"metadata patch contains unsupported fields: {', '.join(sorted(unknown_fields))}"
            )
        if "acl_revision" in metadata and (
            type(metadata["acl_revision"]) is not int or metadata["acl_revision"] < 0
        ):
            raise ValueError("acl_revision must be a non-negative integer")
        for field in ("allowed_users", "allowed_groups"):
            if field in metadata and (
                not isinstance(metadata[field], (list, tuple))
                or any(not isinstance(item, str) or not item for item in metadata[field])
            ):
                raise ValueError(f"{field} must contain non-empty strings")
        if "visibility" in metadata and metadata["visibility"] not in {
            "private", "group", "org_public"
        }:
            raise ValueError("visibility is invalid")
        for field in ("owner_id", "classification"):
            if field in metadata and (
                not isinstance(metadata[field], str) or not metadata[field].strip()
            ):
                raise ValueError(f"{field} must be a non-empty string")

        # Pinecone's update endpoint accepts one vector ID per request.
        # Keep updates ordered; the calling job owns retries and idempotency.
        for vector_id in ids:
            if not vector_id:
                raise ValueError("vector IDs must not be empty")
            try:
                response = await self.client.post(
                    f"{self.base_url}/vectors/update",
                    headers=self._headers,
                    json={
                        "id": vector_id,
                        "namespace": namespace,
                        "setMetadata": metadata,
                    },
                )
            except httpx.HTTPError as exc:
                raise map_transport_error(exc) from exc
            raise_provider_error(response)

    async def delete(self, namespace: str, ids: Sequence[str]) -> None:
        if not namespace:
            raise ValueError("namespace is required")
        if not ids:
            return
        try:
            response = await self.client.post(
                f"{self.base_url}/vectors/delete",
                headers=self._headers,
                json={"namespace": namespace, "ids": list(ids)},
            )
        except httpx.HTTPError as exc:
            raise map_transport_error(exc) from exc
        raise_provider_error(response)
