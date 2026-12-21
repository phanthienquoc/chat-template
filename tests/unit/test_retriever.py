import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.ports.interfaces import AclSnapshot, Embedding
from rag_contracts.vector_record import VectorMetadata, VectorRecord
from rag_core.retrieval.retriever import RagRetriever
from rag_core.testing.in_memory import InMemoryAclResolver, InMemoryVectorStore


class StubEmbeddings:
    async def embed(self, texts):
        return [Embedding(values=(1.0, 0.0)) for _ in texts]


class CapturingVectorStore(InMemoryVectorStore):
    def __init__(self):
        super().__init__()
        self.last_filter = None

    async def query(self, namespace, vector, *, top_k, metadata_filter=None):
        self.last_filter = metadata_filter
        return await super().query(
            namespace, vector, top_k=top_k, metadata_filter=metadata_filter
        )


def tenant():
    return TenantContext(
        issuer="issuer", subject="user-a", tenant_id="tenant-a",
        audience="mcp", scopes=frozenset({"rag:read"}),
    )


def vector(doc_id, visibility="private"):
    return VectorRecord(
        id=f"{doc_id}#hash#p1#c0",
        values=(1.0, 0.0),
        metadata=VectorMetadata(
            tenant_id="tenant-a", doc_id=doc_id, doc_version_hash="hash",
            source_type="pdf", index_version="v1", visibility=visibility,
            owner_id="user-a", file=f"{doc_id}.pdf", page=1, content=f"body {doc_id}",
        ),
    )


@pytest.mark.asyncio
async def test_retriever_requires_authoritative_postcheck():
    vectors = CapturingVectorStore()
    await vectors.upsert("tenant-a", [vector("allowed"), vector("revoked")])
    acl = InMemoryAclResolver()
    acl.snapshots[("tenant-a", "user-a")] = AclSnapshot(frozenset({"finance"}), 4)
    acl.document_permissions[("tenant-a", "user-a", "allowed")] = True
    acl.document_permissions[("tenant-a", "user-a", "revoked")] = False
    retriever = RagRetriever(
        embeddings=StubEmbeddings(), vector_store=vectors, acl_resolver=acl
    )

    result = await retriever.retrieve("policy", tenant=tenant(), top_k=5)

    assert [item.citation.doc_id for item in result] == ["allowed"]
    assert vectors.last_filter["tenant_id"] == {"$eq": "tenant-a"}
    assert vectors.last_filter["index_version"] == {"$eq": "v1"}
    assert vectors.last_sparse_indices
    assert len(vectors.last_sparse_indices) == len(vectors.last_sparse_values)
    assert any("allowed_groups" in branch for branch in vectors.last_filter["$or"])


@pytest.mark.asyncio
async def test_retriever_does_not_return_other_tenant_data():
    vectors = InMemoryVectorStore()
    other = vector("other")
    other_metadata = other.metadata.model_copy(update={"tenant_id": "tenant-b"})
    await vectors.upsert(
        "tenant-a", [VectorRecord(id=other.id, values=other.values, metadata=other_metadata)]
    )
    acl = InMemoryAclResolver()
    acl.document_permissions[("tenant-a", "user-a", "other")] = True
    retriever = RagRetriever(
        embeddings=StubEmbeddings(), vector_store=vectors, acl_resolver=acl
    )
    assert await retriever.retrieve("question", tenant=tenant()) == []


@pytest.mark.asyncio
async def test_retriever_rejects_invalid_top_k():
    retriever = RagRetriever(
        embeddings=StubEmbeddings(),
        vector_store=InMemoryVectorStore(),
        acl_resolver=InMemoryAclResolver(),
    )
    with pytest.raises(ValueError):
        await retriever.retrieve("question", tenant=tenant(), top_k=0)


@pytest.mark.asyncio
async def test_group_visibility_uses_authoritative_group_snapshot():
    vectors = InMemoryVectorStore()
    group_record = vector("group-doc", visibility="group")
    metadata = group_record.metadata.model_copy(
        update={"owner_id": "another-user", "allowed_groups": ("finance",)}
    )
    await vectors.upsert(
        "tenant-a",
        [VectorRecord(id=group_record.id, values=group_record.values, metadata=metadata)],
    )
    acl = InMemoryAclResolver()
    acl.snapshots[("tenant-a", "user-a")] = AclSnapshot(frozenset({"finance"}), 5)
    acl.document_permissions[("tenant-a", "user-a", "group-doc")] = True
    retriever = RagRetriever(
        embeddings=StubEmbeddings(), vector_store=vectors, acl_resolver=acl
    )
    result = await retriever.retrieve("policy", tenant=tenant())
    assert [item.citation.doc_id for item in result] == ["group-doc"]
