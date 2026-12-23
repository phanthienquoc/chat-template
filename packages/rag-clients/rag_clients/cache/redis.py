"""Redis cache adapter with bounded TTLs."""

from __future__ import annotations

from typing import Any

from redis.asyncio import Redis


class RedisCache:
    def __init__(self, *, client: Redis | Any) -> None:
        self.client = client

    @classmethod
    def from_url(cls, url: str) -> "RedisCache":
        if not url.startswith(("redis://", "rediss://")):
            raise ValueError("Redis URL must use redis:// or rediss://")
        return cls(client=Redis.from_url(url, decode_responses=False))

    async def get(self, key: str) -> bytes | None:
        value = await self.client.get(key)
        if value is None:
            return None
        if isinstance(value, str):
            return value.encode()
        return bytes(value)

    async def set(self, key: str, value: bytes, *, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        await self.client.set(key, value, ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        await self.client.delete(key)

    async def close(self) -> None:
        await self.client.aclose()
