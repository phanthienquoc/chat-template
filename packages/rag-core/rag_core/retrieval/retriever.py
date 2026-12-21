"""Hybrid retrieval orchestration with mandatory ACL pre-filter and post-check."""

from __future__ import annotations

from typing import Any, Sequence

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation, RetrievedItem
from rag_contracts.ports.interfaces import AclResolver, EmbeddingProvider, RerankProvider, VectorStore


class RagRetriever:
    def __init__(
        self,
        *,
        embeddings: EmbeddingProvider,
        vector_store: VectorStore,
        acl_resolver: AclResolver,
        reranker: RerankProvider | None = None,
        active_index: str = "v1",
        sparse_encoder: HashingSparseEncoder | None = None,
        hybrid_alpha: float = 0.7,
        candidate_multiplier: int = 4,
    ) -> None:
        if candidate_multiplier < 1:
            raise ValueError("candidate_multiplier must be positive")
        if not active_index:
            raise ValueError("active_index is required")
        if not 0.0 <= hybrid_alpha <= 1.0:
            raise ValueError("hybrid_alpha must be between 0 and 1")
        self.embeddings = embeddings
        self.vector_store = vector_store
        self.acl_resolver = acl_resolver
        self.reranker = reranker
        self.active_index = active_index
        self.sparse_encoder = sparse_encoder or HashingSparseEncoder()
        self.hybrid_alpha = hybrid_alpha
        self.candidate_multiplier = candidate_multiplier

    async def retrieve(
        self,
        query: str,
        *,
        tenant: TenantContext,
        top_k: int = 5,
        metadata_filters: dict[str, Any] | None = None,
        active_index: str | None = None,
    ) -> list[RetrievedItem]:
        if not query.strip():
            raise ValueError("query must not be empty")
        if not 1 <= top_k <= 50:
            raise ValueError("top_k must be between 1 and 50")

        resolved_index = active_index or self.active_index
        if not resolved_index:
            raise ValueError("active_index is required")

        # groups and acl_version come from doc-service, never from JWT claims.
        acl = await self.acl_resolver.resolve(tenant.tenant_id, tenant.subject)
        branches: list[dict[str, Any]] = [
            {"visibility": {"$eq": "org_public"}},
            {"owner_id": {"$eq": tenant.subject}},
            {"allowed_users": {"$in": [tenant.subject]}},
        ]
        if acl.groups:
            branches.append({
                "$and": [
                    {"visibility": {"$eq": "group"}},
                    {"allowed_groups": {"$in": sorted(acl.groups)}},
                ]
            })
        filters: dict[str, Any] = {
            "tenant_id": {"$eq": tenant.tenant_id},
            "index_version": {"$eq": resolved_index},
            "$or": branches,
        }
        if metadata_filters:
            filters = {"$and": [filters, metadata_filters]}

        vectors = await self.embeddings.embed([query])
        if len(vectors) != 1:
            raise RuntimeError("embedding provider must return exactly one vector per input")
        candidate_k = min(50, max(top_k, top_k * self.candidate_multiplier, 20))
        candidates = await self.vector_store.query(
            tenant.tenant_id,
            vectors[0].values,
            top_k=candidate_k,
            metadata_filter=filters,
        )

        # Pinecone metadata is eventually consistent. Authoritative doc-service
        # post-check is mandatory before content can reach prompts or clients.
        safe_items: list[RetrievedItem] = []
        for candidate in candidates:
            metadata = candidate.get("metadata")
            if not isinstance(metadata, dict):
                continue
            doc_id = metadata.get("doc_id")
            content = metadata.get("content")
            if not isinstance(doc_id, str) or not isinstance(content, str) or not content:
                continue
            if not await self.acl_resolver.can_access(
                tenant.tenant_id, tenant.subject, doc_id
            ):
                continue
            source_type = metadata.get("source_type")
            page = metadata.get("page")
            dataset = metadata.get("dataset")
            row_id = metadata.get("row_id")
            citation = Citation(
                doc_id=doc_id,
                file=str(metadata.get("file") or doc_id),
                page=page if source_type == "pdf" else None,
                dataset=str(dataset) if source_type == "csv" and dataset else None,
                row_id=str(row_id) if source_type == "csv" and row_id else None,
            )
            safe_items.append(
                RetrievedItem(
                    citation=citation,
                    score=float(candidate.get("score", 0.0)),
                    content=content,
                )
            )

        if self.reranker and safe_items:
            ranked = await self.reranker.rerank(
                query, [item.content for item in safe_items], top_n=top_k
            )
            selected: list[RetrievedItem] = []
            seen: set[int] = set()
            for result in ranked:
                if 0 <= result.index < len(safe_items) and result.index not in seen:
                    selected.append(safe_items[result.index])
                    seen.add(result.index)
                if len(selected) == top_k:
                    break
            return selected
        return safe_items[:top_k]
