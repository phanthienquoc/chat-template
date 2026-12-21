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
async def test_pinecone_acl_metadata_update_uses_vector_update_endpoint():
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append((request.url.path, payload))
        assert request.url.path.endswith("/vectors/update")
        assert payload["namespace"] == "tenant-a"
        assert payload["setMetadata"]["allowed_users"] == ["user-b"]
        assert payload["setMetadata"]["acl_revision"] == 2
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        await store.update_metadata(
            "tenant-a",
            ["chunk-1", "chunk-2"],
            {"allowed_users": ["user-b"], "acl_revision": 2},
        )

    assert [payload["id"] for _, payload in calls] == ["chunk-1", "chunk-2"]


@pytest.mark.asyncio
async def test_pinecone_acl_metadata_update_rejects_non_acl_fields():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        with pytest.raises(ValueError, match="unsupported fields"):
            await store.update_metadata(
                "tenant-a", ["chunk-1"], {"tenant_id": "tenant-b"}
            )


@pytest.mark.asyncio
async def test_pinecone_acl_metadata_update_is_noop_for_empty_ids():
    def handler(request):
        raise AssertionError("no request should be made")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        await store.update_metadata(
            "tenant-a", [], {"allowed_users": ["user-b"], "acl_revision": 2}
        )


@pytest.mark.asyncio
async def test_pinecone_acl_metadata_update_rejects_boolean_acl_version():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ) as client:
        store = PineconeVectorStore(
            api_key="secret", index_host="https://index.example", client=client
        )
        with pytest.raises(ValueError, match="non-negative integer"):
            await store.update_metadata(
                "tenant-a", ["chunk-1"], {"acl_revision": True}
            )
