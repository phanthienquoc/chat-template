import asyncio
import os
from uuid import uuid4

import pytest

from rag_clients.cache.quotas import RedisQuotaStore


REDIS_URL = os.getenv("RAG_TEST_REDIS_URL")
pytestmark = pytest.mark.skipif(
    not REDIS_URL,
    reason="set RAG_TEST_REDIS_URL to a disposable Redis instance",
)


@pytest.mark.asyncio
async def test_redis_quota_counter_is_atomic_under_concurrency():
    store = RedisQuotaStore.from_url(REDIS_URL or "")
    key = f"it:quota:rpm:{uuid4().hex}"
    try:
        results = await asyncio.gather(
            *[store.consume(key, 1, limit=5, ttl_seconds=60) for _ in range(20)]
        )
        assert sum(result.allowed for result in results) == 5
    finally:
        await store.client.delete(key)
        await store.close()


@pytest.mark.asyncio
async def test_redis_quota_reservation_is_idempotent_and_releasable():
    store = RedisQuotaStore.from_url(REDIS_URL or "")
    suffix = uuid4().hex
    key = f"it:quota:ocr:{suffix}"
    idempotency_key = f"it:quota:ocr:idem:{suffix}"
    try:
        first = await store.consume(
            key, 3, limit=5, ttl_seconds=60, idempotency_key=idempotency_key
        )
        repeated = await store.consume(
            key, 3, limit=5, ttl_seconds=60, idempotency_key=idempotency_key
        )
        assert first.used == 3
        assert repeated.already_consumed is True
        await store.release(key, idempotency_key)
        after_release = await store.consume(
            key, 3, limit=5, ttl_seconds=60, idempotency_key=idempotency_key
        )
        assert after_release.used == 3
    finally:
        await store.client.delete(key, idempotency_key)
        await store.close()
