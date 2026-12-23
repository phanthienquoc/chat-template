"""ACL-aware query cache key construction."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def build_query_cache_key(
    *,
    principal_id: str,
    tenant_id: str,
    query: str,
    filters: dict[str, Any],
    acl_version: int,
    active_index: str,
) -> str:
    if not principal_id or not tenant_id or not active_index:
        raise ValueError("principal_id, tenant_id, and active_index are required")
    if acl_version < 0:
        raise ValueError("acl_version must be non-negative")
    principal_hash = hashlib.sha256(principal_id.encode()).hexdigest()
    payload = {
        "tenant_id": tenant_id,
        "principal_hash": principal_hash,
        "query": query,
        "filters": filters,
        "acl_version": acl_version,
        "active_index": active_index,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return f"rag-query:v1:{digest}"
