"""Deployment-configured tenant allowlist for ACL outbox polling.

The tuple is captured at process startup. Changes require a worker rollout/restart.
"""

from __future__ import annotations

from collections.abc import Sequence


class ConfiguredTenantIdSource:
    """Expose only operator-configured tenant IDs; never discover IDs from events."""

    def __init__(self, tenant_ids: Sequence[str]) -> None:
        if (
            tenant_ids is None
            or isinstance(tenant_ids, (str, bytes))
            or not isinstance(tenant_ids, Sequence)
        ):
            raise ValueError("ACL_SYNC_TENANT_IDS must be a sequence of tenant IDs")
        normalized: list[str] = []
        seen: set[str] = set()
        for tenant_id in tenant_ids:
            if not isinstance(tenant_id, str):
                raise ValueError("ACL_SYNC_TENANT_IDS entries must be strings")
            value = tenant_id.strip()
            if not value:
                raise ValueError("ACL_SYNC_TENANT_IDS must not contain empty tenant IDs")
            if value not in seen:
                normalized.append(value)
                seen.add(value)
        if not normalized:
            raise ValueError("ACL_SYNC_TENANT_IDS must contain at least one tenant ID")
        self._tenant_ids = tuple(normalized)

    async def tenant_ids(self) -> tuple[str, ...]:
        """Return the immutable process-start tenant allowlist."""
        return self._tenant_ids
