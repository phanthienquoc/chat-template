"""PostgreSQL persistence primitives for tenant-scoped document metadata.

Every public operation opens a transaction and sets app.tenant_id locally so
FORCE ROW LEVEL SECURITY remains effective on pooled or reused connections.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from psycopg import AsyncConnection, AsyncTransaction
from psycopg.rows import dict_row

from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate
from rag_contracts.ports.document_repository import (
    AclSyncLease,
    DocumentCreate,
    DocumentSnapshot,
    OutboxRecord,
)


class PostgresDocumentRepository:
    """Initial durable document/version/ACL adapter slice.

    The adapter deliberately exposes only implemented persistence operations in
    this increment. Production injection is deferred until the remaining port
    operations (outbox, deletion, leases and principal-group resolution) land.
    """

    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        self.database_url = database_url

    async def _tenant_connection(
        self, tenant_id: str
    ) -> tuple[AsyncConnection[dict[str, Any]], AsyncTransaction]:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        connection = await AsyncConnection.connect(
            self.database_url, row_factory=dict_row
        )
        transaction = connection.transaction()
        await transaction.__aenter__()
        try:
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
        except BaseException:
            await transaction.__aexit__(*__import__("sys").exc_info())
            await connection.close()
            raise
        return connection, transaction

    async def _close(
        self,
        connection: AsyncConnection[dict[str, Any]],
        transaction: AsyncTransaction,
        error: BaseException | None = None,
    ) -> None:
        try:
            if error is None:
                await transaction.__aexit__(None, None, None)
            else:
                await transaction.__aexit__(type(error), error, error.__traceback__)
        finally:
            await connection.close()

    @staticmethod
    def _snapshot(row: dict[str, Any]) -> DocumentSnapshot:
        return DocumentSnapshot(
            tenant_id=str(row["tenant_id"]),
            doc_id=str(row["doc_id"]),
            owner_id=str(row["owner_id"]),
            filename=str(row["filename"]),
            source_type=SourceType(str(row["source_type"])),
            object_key=str(row["object_key"]),
            checksum_sha256=str(row["doc_version_hash"]),
            size_bytes=int(row["size_bytes"]),
            status=IngestStatus(str(row["status"])),
            event_id=str(row["event_id"]) if row.get("event_id") else None,
            visibility=str(row["visibility"]),
            allowed_users=tuple(row["allowed_users"] or ()),
            allowed_groups=tuple(row["allowed_groups"] or ()),
            classification=str(row["classification"]),
            acl_revision=int(row["acl_revision"]),
            doc_version_hash=str(row["doc_version_hash"]),
        )

    async def create_document(self, document: DocumentCreate) -> DocumentSnapshot:
        if document.size_bytes <= 0:
            raise ValueError("size_bytes must be positive")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", document.checksum_sha256):
            raise ValueError("checksum_sha256 must be a SHA-256 hex digest")
        connection, transaction = await self._tenant_connection(document.tenant_id)
        try:
            await connection.execute(
                "INSERT INTO tenants (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING",
                (document.tenant_id,),
            )
            await connection.execute(
                """
                INSERT INTO documents (
                    tenant_id, doc_id, owner_id, filename, source_type, status
                ) VALUES (%s, %s, %s, %s, %s, 'UPLOADED')
                """,
                (
                    document.tenant_id,
                    document.doc_id,
                    document.owner_id,
                    document.filename,
                    document.source_type.value,
                ),
            )
            await connection.execute(
                """
                INSERT INTO document_versions (
                    tenant_id, doc_id, doc_version_hash, object_key, size_bytes, status
                ) VALUES (%s, %s, %s, %s, %s, 'UPLOADED')
                """,
                (
                    document.tenant_id,
                    document.doc_id,
                    document.checksum_sha256.lower(),
                    document.object_key,
                    document.size_bytes,
                ),
            )
            await connection.execute(
                """
                INSERT INTO document_acl (
                    tenant_id, doc_id, visibility, owner_id,
                    allowed_users, allowed_groups, classification, acl_revision
                ) VALUES (%s, %s, 'private', %s, '{}', '{}', 'internal', 0)
                """,
                (document.tenant_id, document.doc_id, document.owner_id),
            )
            cursor = await connection.execute(
                """
                SELECT d.tenant_id, d.doc_id, d.owner_id, d.filename, d.source_type,
                       d.status, v.object_key, v.doc_version_hash, v.size_bytes,
                       a.visibility, a.allowed_users, a.allowed_groups,
                       a.classification, a.acl_revision
                FROM documents d
                JOIN document_versions v
                  ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                JOIN document_acl a
                  ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                WHERE d.tenant_id = %s AND d.doc_id = %s
                  AND v.doc_version_hash = %s
                """,
                (
                    document.tenant_id,
                    document.doc_id,
                    document.checksum_sha256.lower(),
                ),
            )
            row = await cursor.fetchone()
            if row is None:
                raise RuntimeError("created document could not be read in its transaction")
            snapshot = self._snapshot(row)
            await self._close(connection, transaction)
            return snapshot
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def get_document(
        self, tenant_id: str, doc_id: str
    ) -> DocumentSnapshot | None:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT d.tenant_id, d.doc_id, d.owner_id, d.filename, d.source_type,
                       d.status, v.object_key, v.doc_version_hash, v.size_bytes,
                       a.visibility, a.allowed_users, a.allowed_groups,
                       a.classification, a.acl_revision,
                       (SELECT j.event_id FROM ingest_jobs j
                        WHERE j.tenant_id = d.tenant_id AND j.doc_id = d.doc_id
                        ORDER BY j.created_at DESC LIMIT 1) AS event_id
                FROM documents d
                JOIN document_versions v
                  ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                JOIN document_acl a
                  ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                WHERE d.tenant_id = %s AND d.doc_id = %s
                ORDER BY v.created_at DESC
                LIMIT 1
                """,
                (tenant_id, doc_id),
            )
            row = await cursor.fetchone()
            snapshot = self._snapshot(row) if row else None
            await self._close(connection, transaction)
            return snapshot
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def get_ingest_context(
        self, tenant_id: str, doc_id: str
    ) -> DocumentIngestContext:
        snapshot = await self.get_document(tenant_id, doc_id)
        if snapshot is None or snapshot.status in {
            IngestStatus.DELETING,
            IngestStatus.DELETED,
        }:
            raise KeyError("document not found")
        index_version = await self.get_active_index(tenant_id)
        return DocumentIngestContext(
            tenant_id=snapshot.tenant_id,
            doc_id=snapshot.doc_id,
            owner_id=snapshot.owner_id,
            filename=snapshot.filename,
            object_key=snapshot.object_key,
            doc_version_hash=snapshot.doc_version_hash,
            source_type=snapshot.source_type.value,
            visibility=snapshot.visibility,
            allowed_users=snapshot.allowed_users,
            allowed_groups=snapshot.allowed_groups,
            classification=snapshot.classification,
            index_version=index_version,
        )

    async def get_status(self, tenant_id: str, doc_id: str) -> IngestStatus:
        snapshot = await self.get_document(tenant_id, doc_id)
        if snapshot is None:
            raise KeyError("document not found")
        return snapshot.status

    async def transition_status(
        self,
        *,
        tenant_id: str,
        doc_id: str,
        expected: Sequence[IngestStatus],
        target: IngestStatus,
    ) -> bool:
        if not expected:
            return False
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                UPDATE documents
                   SET status = %s, updated_at = now()
                 WHERE tenant_id = %s AND doc_id = %s AND status = ANY(%s)
                """,
                (target.value, tenant_id, doc_id, [state.value for state in expected]),
            )
            changed = cursor.rowcount == 1
            await self._close(connection, transaction)
            return changed
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def get_active_index(self, tenant_id: str) -> str:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                "SELECT active_index FROM tenants WHERE tenant_id = %s",
                (tenant_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("tenant not found")
            index_version = str(row["active_index"])
            await self._close(connection, transaction)
            return index_version
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def set_active_index(
        self, tenant_id: str, index_version: str, *, expected: str | None = None
    ) -> bool:
        if not index_version:
            raise ValueError("index_version is required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            if expected is None:
                cursor = await connection.execute(
                    """
                    UPDATE tenants SET active_index = %s, updated_at = now()
                    WHERE tenant_id = %s
                    """,
                    (index_version, tenant_id),
                )
            else:
                cursor = await connection.execute(
                    """
                    UPDATE tenants SET active_index = %s, updated_at = now()
                    WHERE tenant_id = %s AND active_index = %s
                    """,
                    (index_version, tenant_id, expected),
                )
            changed = cursor.rowcount == 1
            await self._close(connection, transaction)
            return changed
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def get_chunk_manifest(
        self, tenant_id: str, doc_id: str, doc_version_hash: str, index_version: str
    ) -> tuple[str, ...] | None:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT chunk_ids FROM chunk_manifest
                WHERE tenant_id = %s AND doc_id = %s
                  AND doc_version_hash = %s AND index_version = %s
                """,
                (tenant_id, doc_id, doc_version_hash, index_version),
            )
            row = await cursor.fetchone()
            chunk_ids = tuple(row["chunk_ids"]) if row else None
            await self._close(connection, transaction)
            return chunk_ids
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def put_chunk_manifest(
        self,
        tenant_id: str,
        doc_id: str,
        doc_version_hash: str,
        index_version: str,
        chunk_ids: Sequence[str],
    ) -> None:
        normalized = tuple(chunk_ids)
        if not index_version or not normalized:
            raise ValueError("index_version and a complete non-empty chunk manifest are required")
        if any(not chunk_id for chunk_id in normalized) or len(set(normalized)) != len(normalized):
            raise ValueError("chunk_ids must be non-empty and unique")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            await connection.execute(
                """
                INSERT INTO chunk_manifest (
                    tenant_id, doc_id, doc_version_hash, index_version, chunk_ids
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, doc_id, doc_version_hash, index_version)
                DO UPDATE SET chunk_ids = EXCLUDED.chunk_ids, updated_at = now()
                """,
                (tenant_id, doc_id, doc_version_hash, index_version, list(normalized)),
            )
            await self._close(connection, transaction)
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise


    async def complete_upload(
        self,
        *,
        tenant,
        doc_id: str,
        schema_version: str,
        index_version: str,
        s3_uri: str,
        expected_size_bytes: int,
        expected_checksum_sha256: str,
    ) -> IngestJob:
        """Atomically persist/reuse one ingest job and its outbox event.

        The caller verifies object-store HEAD/checksum before this transaction.
        Queue publication is intentionally performed by a post-commit dispatcher.
        """
        if not schema_version or not index_version or not s3_uri.startswith("s3://"):
            raise ValueError("schema_version, index_version and s3_uri are required")
        if expected_size_bytes <= 0 or not re.fullmatch(
            r"[a-fA-F0-9]{64}", expected_checksum_sha256
        ):
            raise ValueError("expected object size/checksum is invalid")
        tenant_id = tenant.tenant_id
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT d.owner_id, d.source_type, d.status, v.object_key,
                       v.size_bytes, v.doc_version_hash, t.acl_version
                FROM documents d
                JOIN document_versions v
                  ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                JOIN tenants t ON t.tenant_id = d.tenant_id
                WHERE d.tenant_id = %s AND d.doc_id = %s
                  AND v.doc_version_hash = %s
                FOR UPDATE OF d
                """,
                (tenant_id, doc_id, expected_checksum_sha256.lower()),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("document version not found")
            if row["owner_id"] != tenant.subject and "rag:admin" not in tenant.scopes:
                raise PermissionError("only the document owner or tenant admin can complete upload")
            uri_parts = s3_uri.split("/", 3)
            if len(uri_parts) != 4 or uri_parts[3] != str(row["object_key"]):
                raise ValueError("S3 URI does not identify the registered object")
            if int(row["size_bytes"]) != expected_size_bytes:
                raise ValueError("uploaded object size does not match the declared size")
            if str(row["doc_version_hash"]).lower() != expected_checksum_sha256.lower():
                raise ValueError("uploaded object checksum does not match the declared SHA-256")
            idempotency_key = (
                f"{tenant_id}:{doc_id}:{expected_checksum_sha256.lower()}:"
                f"{schema_version}:{index_version}"
            )
            await connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (idempotency_key,),
            )
            existing = await connection.execute(
                """
                SELECT j.event_id, j.idempotency_key, j.tenant_id, j.doc_id,
                       j.state, j.attempt, o.payload
                FROM ingest_jobs j
                LEFT JOIN document_outbox o ON o.event_id = j.event_id
                WHERE j.idempotency_key = %s
                """,
                (idempotency_key,),
            )
            prior = await existing.fetchone()
            if prior is not None:
                if prior["tenant_id"] != tenant_id or prior["doc_id"] != doc_id:
                    raise ValueError("idempotency key is already bound to another document")
                if prior["payload"] is None:
                    raise RuntimeError("durable ingest job is missing its outbox event")
                job = IngestJob.model_validate(prior["payload"])
                await self._close(connection, transaction)
                return job
            if str(row["status"]) not in {IngestStatus.UPLOADED.value, IngestStatus.FAILED.value}:
                raise ValueError("document is not in a completable state")
            event_id = f"evt_{uuid4().hex}"
            job = IngestJob(
                event_id=event_id,
                idempotency_key=idempotency_key,
                tenant_id=tenant_id,
                doc_id=doc_id,
                source_type=SourceType(str(row["source_type"])),
                s3_uri=s3_uri,
                schema_version=schema_version,
                acl_version=int(row["acl_version"]),
                attempt=1,
            )
            payload = json.dumps(job.model_dump(mode="json"))
            await connection.execute(
                """
                INSERT INTO ingest_jobs (
                    event_id, idempotency_key, tenant_id, doc_id, state, attempt
                ) VALUES (%s, %s, %s, %s, 'QUEUED', 1)
                """,
                (event_id, idempotency_key, tenant_id, doc_id),
            )
            await connection.execute(
                """
                INSERT INTO document_outbox (
                    event_id, tenant_id, doc_id, event_type, payload
                ) VALUES (%s, %s, %s, 'document.ingest.requested', %s::jsonb)
                """,
                (event_id, tenant_id, doc_id, payload),
            )
            await connection.execute(
                """
                UPDATE documents SET status = 'QUEUED', updated_at = now()
                WHERE tenant_id = %s AND doc_id = %s
                """,
                (tenant_id, doc_id),
            )
            await connection.execute(
                """
                UPDATE document_versions SET status = 'QUEUED'
                WHERE tenant_id = %s AND doc_id = %s AND doc_version_hash = %s
                """,
                (tenant_id, doc_id, expected_checksum_sha256.lower()),
            )
            await self._close(connection, transaction)
            return job
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def update_acl(
        self, *, tenant, doc_id: str, update: AclUpdate
    ) -> tuple[int, int]:
        """Atomically mutate ACL, both revision scopes, and sync outbox."""
        connection, transaction = await self._tenant_connection(tenant.tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT d.owner_id, a.acl_revision
                FROM documents d JOIN document_acl a
                  ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                WHERE d.tenant_id = %s AND d.doc_id = %s
                FOR UPDATE OF d, a
                """,
                (tenant.tenant_id, doc_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("document not found")
            if row["owner_id"] != tenant.subject and "rag:admin" not in tenant.scopes:
                raise PermissionError("only the document owner or tenant admin can update ACL")
            acl_cursor = await connection.execute(
                """
                UPDATE document_acl
                   SET visibility = %s, allowed_users = %s, allowed_groups = %s,
                       classification = %s, acl_revision = acl_revision + 1,
                       updated_at = now()
                 WHERE tenant_id = %s AND doc_id = %s
                RETURNING acl_revision
                """,
                (update.visibility, list(update.allowed_users), list(update.allowed_groups),
                 update.classification, tenant.tenant_id, doc_id),
            )
            acl_revision = int((await acl_cursor.fetchone())["acl_revision"])
            tenant_cursor = await connection.execute(
                """
                UPDATE tenants SET acl_version = acl_version + 1, updated_at = now()
                WHERE tenant_id = %s RETURNING acl_version
                """,
                (tenant.tenant_id,),
            )
            acl_version = int((await tenant_cursor.fetchone())["acl_version"])
            event_id = f"evt_{uuid4().hex}"
            payload = json.dumps({
                "tenant_id": tenant.tenant_id,
                "doc_id": doc_id,
                "acl_revision": acl_revision,
                "acl_version": acl_version,
            })
            await connection.execute(
                """
                INSERT INTO document_outbox (
                    event_id, tenant_id, doc_id, event_type, payload
                ) VALUES (%s, %s, %s, 'document.acl.sync.requested', %s::jsonb)
                """,
                (event_id, tenant.tenant_id, doc_id, payload),
            )
            await self._close(connection, transaction)
            return acl_revision, acl_version
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def set_principal_groups(
        self, *, tenant_id: str, principal_id: str, groups: Sequence[str]
    ) -> int:
        normalized = tuple(sorted(set(groups)))
        if not principal_id or any(not group for group in normalized):
            raise ValueError("principal_id and non-empty group names are required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            await connection.execute(
                "DELETE FROM tenant_principal_groups WHERE tenant_id = %s AND principal_id = %s",
                (tenant_id, principal_id),
            )
            for group in normalized:
                await connection.execute(
                    """
                    INSERT INTO tenant_principal_groups (tenant_id, principal_id, group_name)
                    VALUES (%s, %s, %s)
                    """,
                    (tenant_id, principal_id, group),
                )
            cursor = await connection.execute(
                """
                UPDATE tenants SET acl_version = acl_version + 1, updated_at = now()
                WHERE tenant_id = %s RETURNING acl_version
                """,
                (tenant_id,),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("tenant not found")
            version = int(row["acl_version"])
            await self._close(connection, transaction)
            return version
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def resolve_acl(
        self, tenant_id: str, principal_id: str
    ) -> tuple[frozenset[str], int]:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT t.acl_version,
                       COALESCE(array_agg(g.group_name) FILTER (WHERE g.group_name IS NOT NULL), '{}') AS groups
                FROM tenants t
                LEFT JOIN tenant_principal_groups g
                  ON g.tenant_id = t.tenant_id AND g.principal_id = %s
                WHERE t.tenant_id = %s
                GROUP BY t.acl_version
                """,
                (principal_id, tenant_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("tenant not found")
            result = (frozenset(row["groups"]), int(row["acl_version"]))
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def can_access(self, tenant_id: str, principal_id: str, doc_id: str) -> bool:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM documents d
                    JOIN document_acl a
                      ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                    WHERE d.tenant_id = %s AND d.doc_id = %s
                      AND d.status NOT IN ('DELETING', 'DELETED')
                      AND (
                        a.visibility = 'org_public'
                        OR a.owner_id = %s
                        OR %s = ANY(a.allowed_users)
                        OR (
                            a.visibility = 'group'
                            AND EXISTS (
                                SELECT 1 FROM tenant_principal_groups g
                                WHERE g.tenant_id = d.tenant_id
                                  AND g.principal_id = %s
                                  AND g.group_name = ANY(a.allowed_groups)
                            )
                        )
                      )
                ) AS allowed
                """,
                (tenant_id, doc_id, principal_id, principal_id, principal_id),
            )
            allowed = bool((await cursor.fetchone())["allowed"])
            await self._close(connection, transaction)
            return allowed
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise


    async def claim_outbox(
        self, *, tenant_id: str, worker_id: str, limit: int = 100,
        lease_seconds: int = 60,
    ) -> list[OutboxRecord]:
        if not worker_id or not 1 <= limit <= 500 or not 1 <= lease_seconds <= 3600:
            raise ValueError("worker_id, bounded limit and bounded lease are required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                WITH candidates AS (
                    SELECT event_id
                    FROM document_outbox
                    WHERE tenant_id = %s AND delivered_at IS NULL
                      AND (lease_until IS NULL OR lease_until <= now())
                    ORDER BY created_at, event_id
                    FOR UPDATE SKIP LOCKED
                    LIMIT %s
                )
                UPDATE document_outbox o
                   SET lease_owner = %s,
                       lease_until = now() + (%s * interval '1 second'),
                       attempts = attempts + 1,
                       last_error = NULL
                  FROM candidates c
                 WHERE o.tenant_id = %s AND o.event_id = c.event_id
                RETURNING o.event_id, o.tenant_id, o.event_type, o.payload,
                          o.created_at, o.attempts, o.lease_owner, o.lease_until
                """,
                (tenant_id, limit, worker_id, lease_seconds, tenant_id),
            )
            rows = await cursor.fetchall()
            records = [
                OutboxRecord(
                    event_id=str(row["event_id"]),
                    tenant_id=str(row["tenant_id"]),
                    event_type=str(row["event_type"]),
                    payload=dict(row["payload"]),
                    created_at=row["created_at"].isoformat(),
                    attempts=int(row["attempts"]),
                    lease_owner=str(row["lease_owner"]),
                    lease_until=row["lease_until"].isoformat(),
                )
                for row in rows
            ]
            await self._close(connection, transaction)
            return records
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def mark_outbox_delivered(
        self, *, tenant_id: str, event_id: str, worker_id: str
    ) -> bool:
        if not worker_id:
            raise ValueError("worker_id is required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                UPDATE document_outbox
                   SET delivered_at = now(), lease_owner = NULL, lease_until = NULL
                 WHERE tenant_id = %s AND event_id = %s AND delivered_at IS NULL
                   AND lease_owner = %s AND lease_until > now()
                """,
                (tenant_id, event_id, worker_id),
            )
            changed = cursor.rowcount == 1
            await self._close(connection, transaction)
            return changed
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def release_outbox(
        self, *, tenant_id: str, event_id: str, worker_id: str, error: str
    ) -> bool:
        if not worker_id:
            raise ValueError("worker_id is required")
        safe_error = error[:2000]
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                UPDATE document_outbox
                   SET lease_owner = NULL, lease_until = NULL, last_error = %s
                 WHERE tenant_id = %s AND event_id = %s AND delivered_at IS NULL
                   AND lease_owner = %s AND lease_until > now()
                """,
                (safe_error, tenant_id, event_id, worker_id),
            )
            changed = cursor.rowcount == 1
            await self._close(connection, transaction)
            return changed
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def acquire_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        lease_seconds: int = 60,
    ) -> AclSyncLease | None:
        if not owner_id or not 1 <= lease_seconds <= 3600:
            raise ValueError("owner_id and bounded lease_seconds are required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                INSERT INTO document_acl_sync_leases (
                    tenant_id, doc_id, owner_id, fencing_token, lease_until
                ) VALUES (%s, %s, %s, 1, now() + (%s * interval '1 second'))
                ON CONFLICT (tenant_id, doc_id) DO UPDATE
                   SET owner_id = EXCLUDED.owner_id,
                       fencing_token = CASE
                           WHEN document_acl_sync_leases.owner_id = EXCLUDED.owner_id
                            AND document_acl_sync_leases.lease_until > now()
                           THEN document_acl_sync_leases.fencing_token
                           ELSE document_acl_sync_leases.fencing_token + 1
                       END,
                       lease_until = EXCLUDED.lease_until,
                       updated_at = now()
                 WHERE document_acl_sync_leases.lease_until <= now()
                    OR document_acl_sync_leases.owner_id = EXCLUDED.owner_id
                RETURNING tenant_id, doc_id, owner_id, fencing_token, lease_until
                """,
                (tenant_id, doc_id, owner_id, lease_seconds),
            )
            row = await cursor.fetchone()
            lease = AclSyncLease(
                tenant_id=str(row["tenant_id"]),
                doc_id=str(row["doc_id"]),
                owner_id=str(row["owner_id"]),
                fencing_token=int(row["fencing_token"]),
                lease_until=row["lease_until"].isoformat(),
            ) if row else None
            await self._close(connection, transaction)
            return lease
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def renew_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        fencing_token: int, lease_seconds: int = 60,
    ) -> AclSyncLease | None:
        if not owner_id or fencing_token <= 0 or not 1 <= lease_seconds <= 3600:
            raise ValueError("owner_id, positive fencing token and bounded lease are required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                UPDATE document_acl_sync_leases
                   SET lease_until = now() + (%s * interval '1 second'), updated_at = now()
                 WHERE tenant_id = %s AND doc_id = %s AND owner_id = %s
                   AND fencing_token = %s AND lease_until > now()
                RETURNING tenant_id, doc_id, owner_id, fencing_token, lease_until
                """,
                (lease_seconds, tenant_id, doc_id, owner_id, fencing_token),
            )
            row = await cursor.fetchone()
            lease = AclSyncLease(
                tenant_id=str(row["tenant_id"]),
                doc_id=str(row["doc_id"]),
                owner_id=str(row["owner_id"]),
                fencing_token=int(row["fencing_token"]),
                lease_until=row["lease_until"].isoformat(),
            ) if row else None
            await self._close(connection, transaction)
            return lease
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def validate_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        fencing_token: int,
    ) -> int | None:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT a.acl_revision
                FROM document_acl_sync_leases l
                JOIN document_acl a
                  ON a.tenant_id = l.tenant_id AND a.doc_id = l.doc_id
                WHERE l.tenant_id = %s AND l.doc_id = %s AND l.owner_id = %s
                  AND l.fencing_token = %s AND l.lease_until > now()
                """,
                (tenant_id, doc_id, owner_id, fencing_token),
            )
            row = await cursor.fetchone()
            revision = int(row["acl_revision"]) if row else None
            await self._close(connection, transaction)
            return revision
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def release_acl_sync_lease(
        self, *, tenant_id: str, doc_id: str, owner_id: str,
        fencing_token: int,
    ) -> bool:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                DELETE FROM document_acl_sync_leases
                WHERE tenant_id = %s AND doc_id = %s AND owner_id = %s
                  AND fencing_token = %s
                """,
                (tenant_id, doc_id, owner_id, fencing_token),
            )
            released = cursor.rowcount == 1
            await self._close(connection, transaction)
            return released
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise
