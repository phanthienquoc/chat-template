"""Atomic Redis-backed quota counters with optional idempotent reservations."""

from __future__ import annotations

from typing import Any

from redis.asyncio import Redis

from rag_core.quotas import QuotaUsage


_CONSUME_SCRIPT = """
local amount = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local ttl = tonumber(ARGV[3])
local use_idempotency = ARGV[4] == "1"
if use_idempotency then
    local previous = redis.call("GET", KEYS[2])
    if previous then
        local used = tonumber(redis.call("GET", KEYS[1]) or "0")
        return {used, 1, redis.call("TTL", KEYS[1]), 1}
    end
end
local used = redis.call("INCRBY", KEYS[1], amount)
if used == amount then
    redis.call("EXPIRE", KEYS[1], ttl)
end
local remaining = redis.call("TTL", KEYS[1])
if used > limit then
    redis.call("DECRBY", KEYS[1], amount)
    return {used - amount, 0, remaining, 0}
end
if use_idempotency then
    redis.call("SET", KEYS[2], amount, "EX", ttl)
end
return {used, 1, remaining, 0}
"""

_RELEASE_SCRIPT = """
local previous = redis.call("GET", KEYS[2])
if not previous then
    return 0
end
local current = tonumber(redis.call("GET", KEYS[1]) or "0")
if current > 0 then
    current = redis.call("DECRBY", KEYS[1], tonumber(previous))
    if current < 0 then
        redis.call("SET", KEYS[1], 0, "KEEPTTL")
    end
end
redis.call("DEL", KEYS[2])
return math.max(0, current)
"""


class RedisQuotaStore:
    def __init__(self, *, client: Any) -> None:
        self.client = client

    @classmethod
    def from_url(cls, url: str) -> "RedisQuotaStore":
        if not url.startswith(("redis://", "rediss://")):
            raise ValueError("Redis URL must use redis:// or rediss://")
        return cls(client=Redis.from_url(url, decode_responses=False))

    async def consume(
        self,
        key: str,
        amount: int,
        *,
        limit: int,
        ttl_seconds: int,
        idempotency_key: str | None = None,
    ) -> QuotaUsage:
        if not key or amount < 1 or limit < 1 or ttl_seconds < 1:
            raise ValueError("quota key, amount, limit and TTL must be positive")
        idem_key = idempotency_key or f"{key}:no-idempotency"
        result = await self.client.eval(
            _CONSUME_SCRIPT,
            2,
            key,
            idem_key,
            amount,
            limit,
            ttl_seconds,
            1 if idempotency_key else 0,
        )
        used, allowed, ttl, already = (int(value) for value in result)
        return QuotaUsage(
            used=used,
            allowed=bool(allowed),
            retry_after_seconds=max(1, ttl),
            already_consumed=bool(already),
        )

    async def release(self, key: str, idempotency_key: str) -> None:
        if not key or not idempotency_key:
            raise ValueError("quota and idempotency keys are required")
        await self.client.eval(_RELEASE_SCRIPT, 2, key, idempotency_key)

    async def close(self) -> None:
        await self.client.aclose()
