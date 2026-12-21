"""Durable, tenant-scoped chunk manifest persistence."""

from __future__ import annotations

from psycopg import AsyncConnection


class PostgresChunkManifestWriter:
    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        self.database_url = database_url

    async def persist(
        self,
        *,
        tenant_id: str,
        doc_id: str,
        doc_version_hash: str,
        index_version: str,
        chunk_ids: tuple[str, ...],
    ) -> None:
        values = (
            ("tenant_id", tenant_id),
            ("doc_id", doc_id),
            ("doc_version_hash", doc_version_hash),
            ("index_version", index_version),
        )
        for name, value in values:
            if not value:
                raise ValueError(f"{name} is required")
        if not chunk_ids or any(not item for item in chunk_ids):
            raise ValueError("chunk_ids must be non-empty")
        if len(set(chunk_ids)) != len(chunk_ids):
            raise ValueError("chunk_ids must be unique")

        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await connection.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (tenant_id,),
                )
                await connection.execute(
                    """
                    INSERT INTO chunk_manifest (
                        tenant_id, doc_id, doc_version_hash, index_version, chunk_ids
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, doc_id, doc_version_hash, index_version)
                    DO UPDATE SET
                        chunk_ids = EXCLUDED.chunk_ids,
                        updated_at = now()
                    """,
                    (tenant_id, doc_id, doc_version_hash, index_version, list(chunk_ids)),
                )
