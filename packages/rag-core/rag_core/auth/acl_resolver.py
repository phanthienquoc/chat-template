"""Short-lived, tenant-scoped ACL lookup against doc-service."""

from __future__ import annotations

import hashlib
import json
from urllib.parse import quote

import httpx

from rag_contracts.ports.errors import ProviderUnavailable
from rag_contracts.ports.interfaces import AclSnapshot, Cache


class DocServiceAclResolver:
    def __init__(
        self,
        *,
        base_url: str,
        service_token: str,
        cache: Cache,
        http_client: httpx.AsyncClient,
        ttl_seconds: int = 30,
    ) -> None:
        if not base_url.startswith("https://") and not base_url.startswith("http://"):
            raise ValueError("base_url must be an absolute HTTP(S) URL")
        if not service_token:
            raise ValueError("service_token is required")
        if not 1 <= ttl_seconds <= 30:
            raise ValueError("ACL cache TTL must be between 1 and 30 seconds")
        self.base_url = base_url.rstrip("/")
        self.service_token = service_token
        self.cache = cache
        self.http_client = http_client
        self.ttl_seconds = ttl_seconds

    async def resolve(self, tenant_id: str, principal_id: str) -> AclSnapshot:
        if not tenant_id or not principal_id:
            raise ValueError("tenant_id and principal_id are required")
        principal_hash = hashlib.sha256(principal_id.encode()).hexdigest()
        cache_key = f"acl:v1:{quote(tenant_id, safe='')}:{principal_hash}"
        try:
            cached = await self.cache.get(cache_key)
        except Exception:
            cached = None
        if cached is not None:
            try:
                payload = json.loads(cached)
                return self._parse_snapshot(payload)
            except (ValueError, TypeError, json.JSONDecodeError):
                try:
                    await self.cache.delete(cache_key)
                except Exception:
                    pass

        url = (
            f"{self.base_url}/internal/v1/tenants/{quote(tenant_id, safe='')}"
            f"/principals/{quote(principal_id, safe='')}/acl"
        )
        try:
            response = await self.http_client.get(
                url,
                headers={"Authorization": f"Bearer {self.service_token}"},
                timeout=5.0,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderUnavailable("doc-service ACL lookup failed") from exc
        snapshot = self._parse_snapshot(response.json())
        try:
            await self.cache.set(
                cache_key,
                json.dumps(
                    {"groups": sorted(snapshot.groups), "acl_version": snapshot.acl_version}
                ).encode(),
                ttl_seconds=self.ttl_seconds,
            )
        except Exception:
            pass
        return snapshot

    @staticmethod
    def _parse_snapshot(payload: object) -> AclSnapshot:
        if not isinstance(payload, dict):
            raise ValueError("ACL response must be an object")
        groups = payload.get("groups")
        version = payload.get("acl_version")
        if (
            not isinstance(groups, list)
            or any(not isinstance(group, str) or not group for group in groups)
            or not isinstance(version, int)
            or isinstance(version, bool)
            or version < 0
        ):
            raise ValueError("ACL response has an invalid groups or acl_version field")
        return AclSnapshot(groups=frozenset(groups), acl_version=version)

    async def can_access(self, tenant_id: str, principal_id: str, doc_id: str) -> bool:
        if not tenant_id or not principal_id or not doc_id:
            return False
        url = (
            f"{self.base_url}/internal/v1/tenants/{quote(tenant_id, safe='')}"
            f"/principals/{quote(principal_id, safe='')}"
            f"/documents/{quote(doc_id, safe='')}/access"
        )
        try:
            response = await self.http_client.get(
                url,
                headers={"Authorization": f"Bearer {self.service_token}"},
                timeout=5.0,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderUnavailable("doc-service document ACL check failed") from exc
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("allowed"), bool):
            raise ValueError("document ACL response must contain a boolean allowed field")
        return payload["allowed"]
