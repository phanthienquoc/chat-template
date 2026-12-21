"""PostgreSQL-backed tenant configuration reads."""

from __future__ import annotations

from psycopg import AsyncConnection


class PostgresTenantConfigStore:
    """Read tenant configuration under the database's tenant RLS policy."""

    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        self.database_url = database_url

    async def get_active_index(self, tenant_id: str) -> str:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await connection.execute("SET TRANSACTION READ ONLY")
                await connection.execute("SET LOCAL ROLE rag_readonly")
                await connection.execute(
                    "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
                )
                cursor = await connection.execute(
                    "SELECT active_index FROM tenants WHERE tenant_id = %s",
                    (tenant_id,),
                )
                row = await cursor.fetchone()
                if row is None or not isinstance(row[0], str) or not row[0].strip():
                    raise LookupError("active index is not configured for this tenant")
                return row[0]
