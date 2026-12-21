"""PostgreSQL document/version repository and transactional ACL outbox."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Sequence
from uuid import uuid4

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from rag_contracts.models import DocumentIngestContext


class PostgresDocumentRepository:
    """Persist document lifecycle and ACL changes under tenant RLS."""

    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        self.database_url = database_url

    async def _set_tenant(self, connection: AsyncConnection[Any], tenant_id: str) -> None:
        await connection.execute(
            "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
        )

    async def create_document_version(
        self, *, tenant_id: str, doc_id: str, owner_id: str, filename: str,
        source_type: str, object_key: str, version_hash: str, size_bytes: int,
    ) -> None:
        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                await connection.execute(
                    "INSERT INTO tenants (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING",
                    (tenant_id,),
                )
                await connection.execute(
                    """
                    INSERT INTO documents
                        (tenant_id, doc_id, owner_id, filename, source_type, status)
                    VALUES (%s, %s, %s, %s, %s, 'UPLOADED')
                    ON CONFLICT (tenant_id, doc_id) DO NOTHING
                    """,
                    (tenant_id, doc_id, owner_id, filename, source_type),
                )
                await connection.execute(
                    """
                    INSERT INTO document_versions
                        (tenant_id, doc_id, doc_version_hash, object_key, size_bytes)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, doc_id, doc_version_hash) DO NOTHING
                    """,
                    (tenant_id, doc_id, version_hash, object_key, size_bytes),
                )
                await connection.execute(
                    """
                    INSERT INTO document_acl (tenant_id, doc_id, visibility, owner_id)
                    VALUES (%s, %s, 'private', %s)
                    ON CONFLICT (tenant_id, doc_id) DO NOTHING
                    """,
                    (tenant_id, doc_id, owner_id),
                )

    async def update_acl(
        self, *, tenant_id: str, doc_id: str, principal_id: str,
        is_admin: bool, visibility: str, allowed_users: Sequence[str],
        allowed_groups: Sequence[str], classification: str,
    ) -> tuple[int, int]:
        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                cursor = await connection.execute(
                    "SELECT owner_id FROM documents WHERE tenant_id = %s AND doc_id = %s FOR UPDATE",
                    (tenant_id, doc_id),
                )
                document = await cursor.fetchone()
                if document is None:
                    raise KeyError("document not found")
                if document[0] != principal_id and not is_admin:
                    raise PermissionError("only the owner or tenant admin can update document ACL")
                acl_cursor = await connection.execute(
                    """
                    UPDATE document_acl
                    SET visibility = %s, allowed_users = %s, allowed_groups = %s,
                        classification = %s, acl_revision = acl_revision + 1,
                        updated_at = now()
                    WHERE tenant_id = %s AND doc_id = %s
                    RETURNING acl_revision
                    """,
                    (
                        visibility, list(allowed_users), list(allowed_groups),
                        classification, tenant_id, doc_id,
                    ),
                )
                acl_row = await acl_cursor.fetchone()
                if acl_row is None:
                    raise LookupError("document ACL row is missing")
                tenant_cursor = await connection.execute(
                    """
                    UPDATE tenants SET acl_version = acl_version + 1, updated_at = now()
                    WHERE tenant_id = %s RETURNING acl_version, active_index
                    """,
                    (tenant_id,),
                )
                tenant_row = await tenant_cursor.fetchone()
                if tenant_row is None:
                    raise LookupError("tenant row is missing")
                version_cursor = await connection.execute(
                    """
                    SELECT doc_version_hash FROM document_versions
                    WHERE tenant_id = %s AND doc_id = %s
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (tenant_id, doc_id),
                )
                version_row = await version_cursor.fetchone()
                if version_row is None:
                    raise LookupError("document version row is missing")
                event_id = uuid4()
                created_at = datetime.now(timezone.utc)
                payload = {
                    "event_id": str(event_id),
                    "tenant_id": tenant_id,
                    "doc_id": doc_id,
                    "doc_version_hash": version_row[0],
                    "index_version": tenant_row[1],
                    "acl_revision": int(acl_row[0]),
                    "tenant_acl_version": int(tenant_row[0]),
                    "created_at": created_at.isoformat(),
                }
                await connection.execute(
                    """
                    INSERT INTO outbox_events
                        (event_id, tenant_id, event_type, aggregate_id, payload, created_at)
                    VALUES (%s, %s, 'document.acl.sync.requested', %s, %s, %s)
                    """,
                    (event_id, tenant_id, doc_id, Jsonb(payload), created_at),
                )
                return int(tenant_row[0]), int(acl_row[0])

    async def get_document(self, tenant_id: str, doc_id: str) -> dict[str, Any] | None:
        async with await AsyncConnection.connect(
            self.database_url, row_factory=dict_row
        ) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                cursor = await connection.execute(
                    """
                    SELECT d.tenant_id, d.doc_id, d.owner_id, d.filename, d.source_type,
                           d.status, v.object_key, v.doc_version_hash, v.size_bytes,
                           a.visibility, a.allowed_users, a.allowed_groups, a.classification
                    FROM documents d
                    JOIN document_versions v
                      ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                    JOIN document_acl a
                      ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                    WHERE d.tenant_id = %s AND d.doc_id = %s
                    ORDER BY v.created_at DESC LIMIT 1
                    """,
                    (tenant_id, doc_id),
                )
                row = await cursor.fetchone()
                return dict(row) if row is not None else None

    async def get_ingest_context(self, tenant_id: str, doc_id: str) -> DocumentIngestContext:
        async with await AsyncConnection.connect(
            self.database_url, row_factory=dict_row
        ) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                cursor = await connection.execute(
                    """
                    SELECT d.tenant_id, d.doc_id, d.owner_id, d.filename, d.source_type,
                           v.object_key, v.doc_version_hash, a.visibility,
                           a.allowed_users, a.allowed_groups, a.classification,
                           a.acl_revision, t.active_index
                    FROM documents d
                    JOIN document_versions v
                      ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                    JOIN document_acl a
                      ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                    JOIN tenants t ON t.tenant_id = d.tenant_id
                    WHERE d.tenant_id = %s AND d.doc_id = %s
                      AND d.status NOT IN ('DELETING', 'DELETED')
                    ORDER BY v.created_at DESC LIMIT 1
                    """,
                    (tenant_id, doc_id),
                )
                row = await cursor.fetchone()
                if row is None:
                    raise KeyError("document not found")
                return DocumentIngestContext(
                    tenant_id=row["tenant_id"], doc_id=row["doc_id"],
                    owner_id=row["owner_id"], filename=row["filename"],
                    object_key=row["object_key"], doc_version_hash=row["doc_version_hash"],
                    source_type=row["source_type"], visibility=row["visibility"],
                    allowed_users=tuple(row["allowed_users"]),
                    allowed_groups=tuple(row["allowed_groups"]),
                    classification=row["classification"], index_version=row["active_index"],
                    acl_revision=int(row["acl_revision"]),
                )

    async def get_status(self, tenant_id: str, doc_id: str) -> str:
        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                cursor = await connection.execute(
                    "SELECT status FROM documents WHERE tenant_id = %s AND doc_id = %s",
                    (tenant_id, doc_id),
                )
                row = await cursor.fetchone()
                if row is None:
                    raise KeyError("document not found")
                return str(row[0])

    async def get_acl_version(self, tenant_id: str) -> int:
        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                cursor = await connection.execute(
                    "SELECT acl_version FROM tenants WHERE tenant_id = %s",
                    (tenant_id,),
                )
                row = await cursor.fetchone()
                if row is None:
                    raise LookupError("tenant ACL version is not configured")
                return int(row[0])

    async def can_access(
        self, tenant_id: str, principal_id: str, doc_id: str,
        groups: Sequence[str] = (),
    ) -> bool:
        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await self._set_tenant(connection, tenant_id)
                cursor = await connection.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM documents d
                        JOIN document_acl a USING (tenant_id, doc_id)
                        WHERE d.tenant_id = %s AND d.doc_id = %s
                          AND d.status NOT IN ('DELETING', 'DELETED')
                          AND (
                            a.visibility = 'org_public' OR a.owner_id = %s
                            OR %s = ANY(a.allowed_users)
                            OR (a.visibility = 'group' AND a.allowed_groups && %s::text[])
                          )
                    )
                    """,
                    (tenant_id, doc_id, principal_id, principal_id, list(groups)),
                )
                row = await cursor.fetchone()
                return bool(row[0]) if row is not None else False
