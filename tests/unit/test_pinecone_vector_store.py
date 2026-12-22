import json
import httpx
import pytest

from rag_contracts.vector_record import VectorMetadata, VectorRecord
from rag_clients.vector_store.pinecone import PineconeVectorStore


def record():
    return VectorRecord(
        id="doc-1#hash#p1#c0",
        values=(0.1, 0.2),
        metadata=VectorMetadata(
            tenant_id="tenant-a", doc_id="doc-1", doc_version_hash="hash",
            source_type="pdf", index_version="v1", visibility="private",
            owner_id="user-a", file="policy.pdf", content="source text",
        ),
    )


@pytest.mark.asyncio
async def test_pinecone_upsert_sends_tenant_metadata():
    def handler(request):
        payload = json.loads(request.content)
        assert payload["namespace"] == "tenant-a"
        assert payload["vectors"][0]["metadata"]["tenant_id"] == "tenant-a"
        dense = payload["vectors"][0]["values"]
        assert abs(sum(value * value for value in dense) ** 0.5 - 1.0) < 1e-9
        return httpx.Response(200, json={"upsertedCount": 1})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        await store.upsert("tenant-a", [record()])


@pytest.mark.asyncio
async def test_pinecone_query_applies_metadata_filter():
    def handler(request):
        payload = __import__("json").loads(request.content)
        assert payload["filter"]["tenant_id"] == {"$eq": "tenant-a"}
        assert payload["sparseVector"] == {"indices": [2], "values": [0.15]}
        assert abs(sum(value * value for value in payload["vector"]) ** 0.5 - 0.7) < 1e-9
        return httpx.Response(
            200,
            json={"matches": [{"id": "id-1", "score": 0.8, "metadata": {"doc_id": "d1"}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        results = await store.query(
            "tenant-a", [0.1, 0.2], top_k=5,
            metadata_filter={"tenant_id": {"$eq": "tenant-a"}},
            sparse_indices=(2,),
            sparse_values=(0.5,),
        )
    assert results[0]["score"] == 0.8


@pytest.mark.asyncio
async def test_pinecone_delete_is_noop_for_empty_ids():
    def handler(request):
        raise AssertionError("no request should be made")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        await store.delete("tenant-a", [])


@pytest.mark.asyncio
async def test_pinecone_update_metadata_targets_exact_namespace_and_vector():
    def handler(request):
        payload = json.loads(request.content)
        assert request.url.path.endswith("/vectors/update")
        assert payload == {
            "namespace": "tenant-a",
            "id": "doc-1#hash#p1#c0",
            "setMetadata": {"acl_revision": 4, "allowed_users": ["user-b"]},
        }
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        await store.update_metadata(
            "tenant-a", "doc-1#hash#p1#c0",
            {"acl_revision": 4, "allowed_users": ["user-b"]},
        )


@pytest.mark.asyncio
async def test_pinecone_update_metadata_rejects_empty_identity_or_metadata():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200))) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        with pytest.raises(ValueError, match="namespace"):
            await store.update_metadata("", "id", {"acl_revision": 1})
        with pytest.raises(ValueError, match="vector_id"):
            await store.update_metadata("tenant-a", "", {"acl_revision": 1})
        with pytest.raises(ValueError, match="metadata"):
            await store.update_metadata("tenant-a", "id", {})
