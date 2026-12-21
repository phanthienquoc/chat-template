import pytest

from rag_clients.cache.quotas import RedisQuotaStore
from rag_core.quotas import QuotaUsage


class FakeRedis:
    def __init__(self):
        self.calls = []

    async def eval(self, script, numkeys, *args):
        self.calls.append((script, numkeys, args))
        if "INCRBY" in script:
            return [3, 1, 42, int(args[-1])]
        return 0

    async def aclose(self):
        return None


@pytest.mark.asyncio
async def test_redis_quota_store_uses_atomic_lua_and_parses_usage():
    client = FakeRedis()
    store = RedisQuotaStore(client=client)
    usage = await store.consume("quota:rpm:tenant:2", 1, limit=60, ttl_seconds=120)
    assert usage == QuotaUsage(
        used=3, allowed=True, retry_after_seconds=42, already_consumed=False
    )
    script, numkeys, args = client.calls[0]
    assert numkeys == 2
    assert "INCRBY" in script
    assert "EXPIRE" in script
    assert args[-1] == 0


@pytest.mark.asyncio
async def test_redis_quota_store_rejects_invalid_parameters_and_supports_release():
    client = FakeRedis()
    store = RedisQuotaStore(client=client)
    with pytest.raises(ValueError):
        await store.consume("key", 0, limit=1, ttl_seconds=1)
    usage = await store.consume(
        "quota:ocr:tenant:month", 3, limit=5, ttl_seconds=60, idempotency_key="idem"
    )
    assert usage.already_consumed is True
    await store.release("quota:ocr:tenant:month", "idem")
    assert "DECRBY" in client.calls[-1][0]
