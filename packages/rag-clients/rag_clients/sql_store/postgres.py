"""PostgreSQL read-only adapter with transaction-local tenant isolation."""

from __future__ import annotations

import re
from typing import Any

from psycopg import AsyncConnection, sql
from psycopg.rows import dict_row

from rag_contracts.auth import TenantContext
from rag_core.observability import (
    current_request_context,
    emit_audit_event,
    sql_fingerprint,
)
from rag_core.sql.guard import guard_readonly_sql


class PostgresSqlStore:
    def __init__(
        self,
        *,
        database_url: str,
        statement_timeout_ms: int = 5000,
        readonly_role: str = "rag_readonly",
    ) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        if not 100 <= statement_timeout_ms <= 30_000:
            raise ValueError("statement_timeout_ms must be between 100 and 30000")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", readonly_role):
            raise ValueError("readonly_role must be a safe SQL identifier")
        self.database_url = database_url
        self.statement_timeout_ms = statement_timeout_ms
        self.readonly_role = readonly_role

    async def fetch_readonly(
        self,
        statement: str,
        parameters: dict[str, Any],
        *,
        tenant: TenantContext,
        allowed_datasets: frozenset[str],
        allowed_tables: frozenset[str],
        max_rows: int = 200,
    ) -> list[dict[str, Any]]:
        if not statement.strip():
            raise ValueError("statement must not be empty")
        if not tenant.tenant_id:
            raise ValueError("verified tenant context is required")
        if not allowed_datasets:
            raise PermissionError("no accessible datasets")
        if not allowed_tables:
            raise PermissionError("no accessible dataset tables")
        if not 1 <= max_rows <= 200:
            raise ValueError("max_rows must be between 1 and 200")

        try:
            safe_statement = guard_readonly_sql(
                statement,
                allowed_tables=allowed_tables,
                max_rows=max_rows,
            )
            async with await AsyncConnection.connect(
                self.database_url,
                row_factory=dict_row,
            ) as connection:
                async with connection.transaction():
                    await connection.execute("SET TRANSACTION READ ONLY")
                    await connection.execute(
                        "SELECT set_config('app.tenant_id', %s, true)",
                        (tenant.tenant_id,),
                    )
                    await connection.execute(
                        "SELECT set_config('statement_timeout', %s, true)",
                        (f"{self.statement_timeout_ms}ms",),
                    )
                    await connection.execute(
                        sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(self.readonly_role))
                    )
                    await connection.execute(
                        "SELECT set_config('app.allowed_datasets', %s, true)",
                        (",".join(sorted(allowed_datasets)),),
                    )
                    cursor = await connection.execute(safe_statement, parameters)
                    rows = [dict(row) for row in await cursor.fetchmany(max_rows)]
        except Exception:
            self._emit_sql_audit(
                statement=statement, tenant=tenant, allowed_datasets=allowed_datasets, status="error"
            )
            raise
        self._emit_sql_audit(
            statement=statement, tenant=tenant, allowed_datasets=allowed_datasets, status="success"
        )
        return rows

    @staticmethod
    def _emit_sql_audit(
        *,
        statement: str,
        tenant: TenantContext,
        allowed_datasets: frozenset[str],
        status: str,
    ) -> None:
        if current_request_context() is None:
            return
        emit_audit_event(
            tenant_id=tenant.tenant_id,
            user_id=tenant.subject,
            tool_name="sql.execute",
            target_ids=tuple(sorted(allowed_datasets)),
            status=status,
            sql_fingerprint=sql_fingerprint(statement),
        )
