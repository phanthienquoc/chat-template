"""Tenant-scoped, read-only active-index projection from PostgreSQL."""

from __future__ import annotations

from psycopg import AsyncConnection
from psycopg.rows import dict_row


class PostgresTenantConfigStore:
    """Resolve tenants.active_index under transaction-local tenant RLS."""

    def __init__(self, *, database_url: str, readonly_role: str = "rag_readonly") -> None:
        if not database_url:
            raise ValueError("database_url is required")
        if not readonly_role or not readonly_role.replace("_", "").isalnum():
            raise ValueError("readonly_role must be a safe SQL identifier")
        self.database_url = database_url
        self.readonly_role = readonly_role

    async def get_active_index(self, tenant_id: str) -> str | None:
        if not tenant_id:
            raise ValueError("verified tenant_id is required")
        async with await AsyncConnection.connect(
            self.database_url, row_factory=dict_row
        ) as connection:
            async with connection.transaction():
                await connection.execute("SET TRANSACTION READ ONLY")
                await connection.execute(
                    "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
                )
                await connection.execute(
                    f'SET LOCAL ROLE "{self.readonly_role}"'
                )
                cursor = await connection.execute(
                    "SELECT active_index FROM tenants WHERE tenant_id = %s",
                    (tenant_id,),
                )
                row = await cursor.fetchone()
                if row is None:
                    return None
                value = row["active_index"]
                return value if isinstance(value, str) and value else None
