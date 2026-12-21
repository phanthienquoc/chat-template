import pytest

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.vector_record import VectorMetadata, VectorRecord
from rag_core.testing.in_memory import InMemoryCache, InMemoryJobQueue, InMemoryVectorStore


def job(event_id="evt-1"):
    return IngestJob(
        event_id=event_id, idempotency_key="t1:d1:hash:v1", tenant_id="t1",
        doc_id="d1", source_type=SourceType.PDF, s3_uri="s3://raw/t1/doc.pdf",
        schema_version="v1", acl_version=1,
    )


def record(record_id="d1#hash#p1#c0", value=1.0):
    return VectorRecord(
        id=record_id, values=(value, 0.0),
        metadata=VectorMetadata(
            tenant_id="t1", doc_id="d1", doc_version_hash="hash", source_type="pdf",
            index_version="v1", visibility="private", owner_id="u1",
        ),
    )


@pytest.mark.asyncio
async def test_cache_round_trip_and_delete():
    cache = InMemoryCache()
    await cache.set("k", b"value", ttl_seconds=10)
    assert await cache.get("k") == b"value"
    await cache.delete("k")
    assert await cache.get("k") is None


@pytest.mark.asyncio
async def test_queue_deduplicates_pending_event_ids():
    queue = InMemoryJobQueue()
    await queue.publish(job())
    await queue.publish(job())
    assert await queue.receive() == [job()]


@pytest.mark.asyncio
async def test_vector_store_filters_and_ranks():
    store = InMemoryVectorStore()
    await store.upsert("t1", [record("a", 0.2), record("b", 0.9)])
    results = await store.query(
        "t1", (1.0, 0.0), top_k=2, metadata_filter={"tenant_id": "t1"}
    )
    assert [item["id"] for item in results] == ["b", "a"]


@pytest.mark.asyncio
async def test_vector_store_delete_is_idempotent():
    store = InMemoryVectorStore()
    await store.upsert("t1", [record()])
    await store.delete("t1", ["d1#hash#p1#c0"])
    await store.delete("t1", ["d1#hash#p1#c0"])
    assert await store.query("t1", (1.0, 0.0), top_k=5) == []


@pytest.mark.asyncio
async def test_vector_store_acl_metadata_update_preserves_vector_and_content():
    store = InMemoryVectorStore()
    original = record()
    await store.upsert("t1", [original])

    await store.update_metadata(
        "t1",
        [original.id],
        {"visibility": "group", "allowed_groups": ["finance"], "acl_revision": 3},
    )

    updated = store.records["t1"][original.id]
    assert updated.values == original.values
    assert updated.metadata.content == original.metadata.content
    assert updated.metadata.visibility == "group"
    assert updated.metadata.allowed_groups == ("finance",)
    assert updated.metadata.acl_revision == 3


@pytest.mark.asyncio
async def test_vector_store_acl_metadata_update_rejects_tenant_reassignment():
    store = InMemoryVectorStore()
    original = record()
    await store.upsert("t1", [original])

    with pytest.raises(ValueError, match="unsupported fields"):
        await store.update_metadata("t1", [original.id], {"tenant_id": "t2"})

    assert store.records["t1"][original.id].metadata.tenant_id == "t1"
