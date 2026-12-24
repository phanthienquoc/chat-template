"""PostgreSQL persistence primitives for tenant-scoped document metadata.

Every public operation opens a transaction and sets app.tenant_id locally so
FORCE ROW LEVEL SECURITY remains effective on pooled or reused connections.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from psycopg import AsyncConnection, AsyncTransaction, sql
from psycopg.rows import dict_row

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate, DocumentIngestContext
from rag_contracts.ports.document_repository import (
    AclSyncLease,
    ChunkManifestRecord,
    IngestCompletionResult,
    DeletionContext,
    DeletionProgress,
    DeletionResourceProgress,
    DeletionResourceType,
    DeletionManifestRecord,
    DeletionVersionRecord,
    DeletionCsvDatasetRecord,
    DocumentDeletionSnapshot,
    DeletionStep,
    DocumentCreate,
    DocumentListing,
    DocumentVersionUnavailable,
    CsvSchemaColumn,
    CsvSchemaSnapshot,
    CsvSchemaUnavailable,
    DocumentSnapshot,
    OutboxRecord,
)




def _csv_dataset_names(tenant_id: str, dataset_id: str) -> tuple[str, str]:
    """Return the same deterministic identifiers as the canonical CSV loader."""
    digest = hashlib.sha256(f"{tenant_id}\0{dataset_id}".encode("utf-8")).hexdigest()[:24]
    return f"csv_data_{digest}", f"csv_dataset_{digest}"


class PostgresDocumentRepository:
    """Durable tenant-scoped document, ACL, outbox and deletion adapter.

    Every public operation owns a transaction with transaction-local tenant RLS.
    External object/vector/queue side effects remain outside database transactions.
    """

    @classmethod
    def from_dsn(cls, dsn: str) -> "PostgresDocumentRepository":
        """Create a repository bound to a DSN, never to a tenant identity."""
        return cls(database_url=dsn)

    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        self.database_url = database_url

    async def _tenant_connection(
        self, tenant_id: str, *, repeatable_read: bool = False
    ) -> tuple[AsyncConnection[dict[str, Any]], AsyncTransaction]:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        connection = await AsyncConnection.connect(
            self.database_url, row_factory=dict_row
        )
        transaction = connection.transaction()
        await transaction.__aenter__()
        try:
            # PostgreSQL requires isolation to be selected before the first query.
            if repeatable_read:
                await connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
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
                "UPDATE documents SET current_version_hash = %s WHERE tenant_id = %s AND doc_id = %s",
                (document.checksum_sha256.lower(), document.tenant_id, document.doc_id),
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
                 AND v.doc_version_hash = d.current_version_hash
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
                LEFT JOIN document_versions v
                  ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                 AND v.doc_version_hash = d.current_version_hash
                JOIN document_acl a
                  ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                WHERE d.tenant_id = %s AND d.doc_id = %s
                LIMIT 1
                """,
                (tenant_id, doc_id),
            )
            row = await cursor.fetchone()
            if row is not None and row.get("doc_version_hash") is None:
                raise DocumentVersionUnavailable("document current version is unresolved")
            snapshot = self._snapshot(row) if row else None
            await self._close(connection, transaction)
            return snapshot
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def list_documents(
        self, tenant_id: str, *, source_type: SourceType | None = None, limit: int = 500
    ) -> DocumentListing:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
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
                LEFT JOIN document_versions v
                  ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                 AND v.doc_version_hash = d.current_version_hash
                JOIN document_acl a
                  ON a.tenant_id = d.tenant_id AND a.doc_id = d.doc_id
                WHERE d.tenant_id = %s
                  AND (%s IS NULL OR d.source_type = %s)
                ORDER BY d.doc_id ASC
                LIMIT %s
                """,
                (tenant_id, source_type.value if source_type else None,
                 source_type.value if source_type else None, limit + 1),
            )
            rows = await cursor.fetchall()
            if any(row.get("doc_version_hash") is None for row in rows):
                raise DocumentVersionUnavailable("one or more document current versions are unresolved")
            truncated = len(rows) > limit
            documents = tuple(self._snapshot(row) for row in rows[:limit])
            await self._close(connection, transaction)
            return DocumentListing(documents=documents, truncated=truncated)
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def get_csv_schema(
        self, tenant_id: str, dataset_id: str
    ) -> CsvSchemaSnapshot | None:
        """Read only the registry-selected generated masked view under tenant RLS."""
        if not tenant_id or not dataset_id:
            raise ValueError("tenant_id and dataset_id are required")
        connection, transaction = await self._tenant_connection(tenant_id, repeatable_read=True)
        try:
            cursor = await connection.execute(
                """
                SELECT doc_id, table_name, allowed_columns, masked_columns
                FROM csv_datasets
                WHERE tenant_id = %s AND dataset_id = %s
                """,
                (tenant_id, dataset_id),
            )
            registry = await cursor.fetchone()
            if registry is None:
                await self._close(connection, transaction)
                return None
            view_name = registry.get("table_name")
            if not isinstance(view_name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", view_name):
                raise CsvSchemaUnavailable("generated CSV view identity is invalid")
            allowed = tuple(registry.get("allowed_columns") or ())
            masked = tuple(registry.get("masked_columns") or ())
            if (
                len(set(allowed)) != len(allowed)
                or len(set(masked)) != len(masked)
                or set(allowed).intersection(masked)
                or any(not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,127}", name) for name in (*allowed, *masked))
            ):
                raise CsvSchemaUnavailable("CSV schema registry metadata is inconsistent")
            cursor = await connection.execute(
                """
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = %s
                ORDER BY ordinal_position
                LIMIT 260
                """,
                (view_name,),
            )
            rows = await cursor.fetchall()
            system_columns = {"tenant_id", "dataset_id", "row_id"}
            visible = [row for row in rows if row["column_name"] not in system_columns]
            registry_columns = set(allowed).union(masked)
            visible_names = {row["column_name"] for row in visible}
            if (
                not visible
                or not visible_names.issubset(registry_columns)
                or (len(rows) < 260 and visible_names != registry_columns)
                or len(registry_columns) < len(visible_names)
            ):
                raise CsvSchemaUnavailable("generated CSV view does not match its registry")
            truncated = len(visible) > 256
            columns = tuple(
                CsvSchemaColumn(
                    name=str(row["column_name"]),
                    data_type=str(row["data_type"])[:64],
                    nullable=str(row["is_nullable"]).upper() == "YES",
                    masked=str(row["column_name"]) in set(masked),
                )
                for row in visible[:256]
            )
            result = CsvSchemaSnapshot(
                dataset_id=dataset_id,
                doc_id=str(registry["doc_id"]),
                columns=columns,
                truncated=truncated,
            )
            await self._close(connection, transaction)
            return result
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
        if not all((tenant_id, doc_id, doc_version_hash, index_version)) or not normalized:
            raise ValueError(
                "tenant, document, version, index and a complete non-empty manifest are required"
            )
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
                DO NOTHING
                """,
                (tenant_id, doc_id, doc_version_hash, index_version, list(normalized)),
            )
            persisted_cursor = await connection.execute(
                """
                SELECT chunk_ids
                FROM chunk_manifest
                WHERE tenant_id = %s AND doc_id = %s
                  AND doc_version_hash = %s AND index_version = %s
                FOR UPDATE
                """,
                (tenant_id, doc_id, doc_version_hash, index_version),
            )
            persisted = await persisted_cursor.fetchone()
            if persisted is None:
                raise RuntimeError("chunk manifest insert did not produce a persisted record")
            if tuple(persisted["chunk_ids"] or ()) != normalized:
                raise ValueError(
                    "conflicting immutable chunk manifest for the same document/index version"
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
                       j.doc_version_hash, j.index_version, j.state, j.attempt, o.payload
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
                prior_version = prior["doc_version_hash"]
                prior_index = prior["index_version"]
                if prior_version is None and prior_index is None:
                    # Backfill a legacy job only after its exact idempotency key
                    # (including checksum and index version) has matched above.
                    job_identity_cursor = await connection.execute(
                        """
                        UPDATE ingest_jobs
                        SET doc_version_hash = %s, index_version = %s
                        WHERE event_id = %s
                          AND tenant_id = %s AND doc_id = %s
                          AND doc_version_hash IS NULL AND index_version IS NULL
                        RETURNING event_id
                        """,
                        (
                            expected_checksum_sha256.lower(),
                            index_version,
                            prior["event_id"],
                            tenant_id,
                            doc_id,
                        ),
                    )
                    if await job_identity_cursor.fetchone() is None:
                        raise RuntimeError("legacy ingest job identity changed during replay")

                    # The dispatcher publishes the durable outbox payload, not this
                    # method's return value. Keep both representations in sync so a
                    # legacy replay cannot enqueue a job without immutable routing identity.
                    outbox_identity_cursor = await connection.execute(
                        """
                        UPDATE document_outbox
                        SET payload = payload || jsonb_build_object(
                            'doc_version_hash', %s,
                            'index_version', %s
                        )
                        WHERE tenant_id = %s AND event_id = %s
                          AND event_type = 'document.ingest.requested'
                        RETURNING event_id
                        """,
                        (
                            expected_checksum_sha256.lower(),
                            index_version,
                            tenant_id,
                            prior["event_id"],
                        ),
                    )
                    if await outbox_identity_cursor.fetchone() is None:
                        raise RuntimeError("legacy ingest job is missing its durable outbox event")
                elif (
                    str(prior_version or "") != expected_checksum_sha256.lower()
                    or str(prior_index or "") != index_version
                ):
                    raise ValueError("ingest event is bound to another document or index version")
                prior_payload = dict(prior["payload"])
                prior_payload["doc_version_hash"] = expected_checksum_sha256.lower()
                prior_payload["index_version"] = index_version
                job = IngestJob.model_validate(prior_payload)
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
                doc_version_hash=expected_checksum_sha256.lower(),
                index_version=index_version,
            )
            payload = json.dumps(job.model_dump(mode="json"))
            await connection.execute(
                """
                INSERT INTO ingest_jobs (
                    event_id, idempotency_key, tenant_id, doc_id,
                    doc_version_hash, index_version, state, attempt
                ) VALUES (%s, %s, %s, %s, %s, %s, 'QUEUED', 1)
                """,
                (
                    event_id, idempotency_key, tenant_id, doc_id,
                    expected_checksum_sha256.lower(), index_version,
                ),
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
            # Serialize full-set replacement for this tenant/principal. Without a
            # transaction-scoped lock, concurrent DELETE+INSERT sequences can
            # interleave and leave a union of two snapshots (or hit the unique key).
            lock_identity = json.dumps(
                [tenant_id, principal_id], separators=(",", ":")
            )
            await connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"principal-groups:{lock_identity}",),
            )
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
        self, *, tenant_id: str, event_type: str, worker_id: str,
        limit: int = 100, lease_seconds: int = 60,
    ) -> list[OutboxRecord]:
        if not event_type.strip():
            raise ValueError("event_type is required")
        if not worker_id or not 1 <= limit <= 500 or not 1 <= lease_seconds <= 3600:
            raise ValueError("worker_id, bounded limit and bounded lease are required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                WITH candidates AS (
                    SELECT event_id
                    FROM document_outbox
                    WHERE tenant_id = %s AND event_type = %s AND delivered_at IS NULL
                      AND (lease_until IS NULL OR lease_until <= now())
                      AND (
                          event_type <> 'document.ingest.requested'
                          OR (
                              jsonb_typeof(payload) = 'object'
                              AND payload ? 'doc_version_hash'
                              AND jsonb_typeof(payload->'doc_version_hash') = 'string'
                              AND payload->>'doc_version_hash' <> ''
                              AND payload ? 'index_version'
                              AND jsonb_typeof(payload->'index_version') = 'string'
                              AND payload->>'index_version' <> ''
                          )
                      )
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
                (tenant_id, event_type, limit, worker_id, lease_seconds, tenant_id),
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
            # Keep the row as the monotonic fencing-token counter. Deleting it
            # would let a later INSERT restart at token 1 and revive stale owners.
            cursor = await connection.execute(
                """
                UPDATE document_acl_sync_leases
                   SET lease_until = now(), updated_at = now()
                 WHERE tenant_id = %s AND doc_id = %s AND owner_id = %s
                   AND fencing_token = %s AND lease_until > now()
                """,
                (tenant_id, doc_id, owner_id, fencing_token),
            )
            released = cursor.rowcount == 1
            await self._close(connection, transaction)
            return released
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise


    @staticmethod
    def _deletion_progress(row: dict[str, Any]) -> DeletionProgress:
        return DeletionProgress(
            operation_id=str(row["operation_id"]),
            tenant_id=str(row["tenant_id"]),
            doc_id=str(row["doc_id"]),
            idempotency_key=str(row["idempotency_key"]),
            state=str(row["state"]),
            vectors_deleted=bool(row["vectors_deleted"]),
            csv_dataset_deleted=bool(row["csv_dataset_deleted"]),
            object_deleted=bool(row["object_deleted"]),
            last_error=str(row["last_error"]) if row.get("last_error") else None,
        )

    async def get_deletion_progress(
        self, tenant_id: str, doc_id: str, idempotency_key: str
    ) -> DeletionProgress | None:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT operation_id, tenant_id, doc_id, idempotency_key, state,
                       vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                FROM document_deletion_operations
                WHERE tenant_id = %s AND doc_id = %s AND idempotency_key = %s
                """,
                (tenant_id, doc_id, idempotency_key),
            )
            row = await cursor.fetchone()
            result = self._deletion_progress(row) if row else None
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def begin_deletion(
        self, *, tenant: TenantContext, doc_id: str, idempotency_key: str
    ) -> DeletionProgress:
        if not idempotency_key or len(idempotency_key) > 255:
            raise ValueError("idempotency_key must contain 1..255 characters")
        tenant_id = tenant.tenant_id
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            await connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"delete:{tenant_id}:{idempotency_key}",),
            )
            existing_cursor = await connection.execute(
                """
                SELECT operation_id, tenant_id, doc_id, idempotency_key, state,
                       vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                FROM document_deletion_operations
                WHERE tenant_id = %s AND idempotency_key = %s
                FOR UPDATE
                """,
                (tenant_id, idempotency_key),
            )
            existing = await existing_cursor.fetchone()
            if existing is not None:
                if str(existing["doc_id"]) != doc_id:
                    raise ValueError("deletion idempotency key is already bound to another document")

                # Idempotent replay is still an authorized operation. Do not disclose
                # progress or restart a retryable deletion to a different tenant user.
                document_cursor = await connection.execute(
                    """
                    SELECT owner_id, status FROM documents
                    WHERE tenant_id = %s AND doc_id = %s
                    FOR UPDATE
                    """,
                    (tenant_id, doc_id),
                )
                document = await document_cursor.fetchone()
                if document is None:
                    raise KeyError("document not found")
                if document["owner_id"] != tenant.subject and "rag:admin" not in tenant.scopes:
                    raise PermissionError("only the document owner or tenant admin can delete")

                operation_state = str(existing["state"])
                document_state = str(document["status"])
                if operation_state in {"DELETING", "RETRYABLE"} and document_state != IngestStatus.DELETING.value:
                    raise ValueError("document must remain DELETING while deletion is active or retryable")
                if operation_state == "DELETED" and document_state != IngestStatus.DELETED.value:
                    raise ValueError("deleted operation requires a DELETED document")

                if operation_state == "RETRYABLE":
                    retry_cursor = await connection.execute(
                        """
                        UPDATE document_deletion_operations
                        SET state = 'DELETING', last_error = NULL, updated_at = now()
                        WHERE tenant_id = %s AND operation_id = %s AND state = 'RETRYABLE'
                        RETURNING operation_id, tenant_id, doc_id, idempotency_key, state,
                                  vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                        """,
                        (tenant_id, existing["operation_id"]),
                    )
                    retried = await retry_cursor.fetchone()
                    if retried is None:
                        raise ValueError("deletion operation is no longer retryable")
                    existing = retried
                result = self._deletion_progress(existing)
                await self._close(connection, transaction)
                return result

            cursor = await connection.execute(
                """
                SELECT d.owner_id, d.status
                FROM documents d
                WHERE d.tenant_id = %s AND d.doc_id = %s
                FOR UPDATE
                """,
                (tenant_id, doc_id),
            )
            document = await cursor.fetchone()
            if document is None:
                raise KeyError("document not found")
            if document["owner_id"] != tenant.subject and "rag:admin" not in tenant.scopes:
                raise PermissionError("only the document owner or tenant admin can delete")
            if str(document["status"]) == IngestStatus.DELETED.value:
                raise ValueError("document is already deleted")
            if str(document["status"]) == IngestStatus.DELETING.value:
                raise ValueError("document already has an active deletion operation")
            if str(document["status"]) not in {
                IngestStatus.INDEXED.value,
                IngestStatus.FAILED.value,
            }:
                raise ValueError("document is not in a deletable state")

            await connection.execute(
                """
                UPDATE documents SET status = 'DELETING', updated_at = now()
                WHERE tenant_id = %s AND doc_id = %s
                """,
                (tenant_id, doc_id),
            )
            await connection.execute(
                "UPDATE tenants SET acl_version = acl_version + 1, updated_at = now() WHERE tenant_id = %s",
                (tenant_id,),
            )
            operation_id = f"del_{uuid4().hex}"
            insert_cursor = await connection.execute(
                """
                INSERT INTO document_deletion_operations (
                    operation_id, tenant_id, doc_id, idempotency_key, state
                ) VALUES (%s, %s, %s, %s, 'DELETING')
                RETURNING operation_id, tenant_id, doc_id, idempotency_key, state,
                          vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                """,
                (operation_id, tenant_id, doc_id, idempotency_key),
            )
            result = self._deletion_progress(await insert_cursor.fetchone())
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def load_deletion_snapshot(
        self, *, tenant_id: str, operation_id: str
    ) -> DocumentDeletionSnapshot:
        """Return the immutable all-version deletion snapshot for one operation (QA-0030)."""
        connection, transaction = await self._tenant_connection(
            tenant_id, repeatable_read=True
        )
        try:
            op_cursor = await connection.execute(
                """SELECT doc_id, state FROM document_deletion_operations
                   WHERE tenant_id = %s AND operation_id = %s FOR UPDATE""",
                (tenant_id, operation_id),
            )
            operation = await op_cursor.fetchone()
            if operation is None:
                raise KeyError("deletion operation not found")
            if str(operation["state"]) not in {"DELETING", "RETRYABLE"}:
                raise ValueError("deletion operation is not active")
            saved_cursor = await connection.execute(
                """SELECT snapshot FROM document_deletion_snapshots
                   WHERE tenant_id = %s AND operation_id = %s""",
                (tenant_id, operation_id),
            )
            saved = await saved_cursor.fetchone()
            if saved is not None:
                raw = saved["snapshot"]
                payload = raw if isinstance(raw, dict) else json.loads(raw)
                doc_id = str(operation["doc_id"])
                if not isinstance(payload, dict) or str(payload.get("doc_id", "")) != doc_id:
                    raise ValueError("persisted deletion snapshot document identity does not match its operation")
                raw_versions = payload.get("versions")
                raw_datasets = payload.get("csv_datasets")
                if not isinstance(raw_versions, list) or not isinstance(raw_datasets, list):
                    raise ValueError("persisted deletion snapshot resource collections are malformed")
                version_hashes: set[str] = set()
                object_keys: set[str] = set()
                versions: list[DeletionVersionRecord] = []
                for version in raw_versions:
                    if not isinstance(version, dict):
                        raise ValueError("persisted deletion version identity is malformed")
                    version_hash = str(version.get("doc_version_hash", ""))
                    object_key = str(version.get("object_key", ""))
                    if not version_hash or not object_key or version_hash in version_hashes or object_key in object_keys:
                        raise ValueError("persisted deletion snapshot has missing or duplicate version resources")
                    version_hashes.add(version_hash)
                    object_keys.add(object_key)
                    raw_manifests = version.get("manifests")
                    if not isinstance(raw_manifests, list) or not raw_manifests:
                        raise ValueError("persisted deletion version has no authoritative manifest record")
                    index_versions: set[str] = set()
                    manifests: list[DeletionManifestRecord] = []
                    for manifest in raw_manifests:
                        if not isinstance(manifest, dict):
                            raise ValueError("persisted deletion manifest identity is malformed")
                        manifest_version = str(manifest.get("doc_version_hash", ""))
                        index_version = str(manifest.get("index_version", ""))
                        chunks = tuple(manifest.get("chunk_ids") or ())
                        if (
                            manifest_version != version_hash
                            or not index_version
                            or index_version in index_versions
                            or not chunks
                            or any(not chunk for chunk in chunks)
                            or len(set(chunks)) != len(chunks)
                        ):
                            raise ValueError("persisted deletion snapshot has inconsistent or duplicate manifest resources")
                        index_versions.add(index_version)
                        manifests.append(DeletionManifestRecord(
                            doc_version_hash=manifest_version,
                            index_version=index_version,
                            chunk_ids=chunks,
                        ))
                    versions.append(DeletionVersionRecord(
                        doc_version_hash=version_hash,
                        object_key=object_key,
                        manifests=tuple(manifests),
                    ))
                dataset_ids: set[str] = set()
                datasets: list[DeletionCsvDatasetRecord] = []
                for dataset in raw_datasets:
                    if not isinstance(dataset, dict):
                        raise ValueError("persisted CSV dataset identity is malformed")
                    item = DeletionCsvDatasetRecord(**dataset)
                    expected_table, expected_view = _csv_dataset_names(tenant_id, item.dataset_id)
                    if (
                        not item.dataset_id
                        or item.dataset_id in dataset_ids
                        or item.schema_name != "public"
                        or item.table_name != expected_table
                        or item.view_name != expected_view
                    ):
                        raise ValueError("persisted deletion snapshot has invalid or duplicate CSV resource identities")
                    dataset_ids.add(item.dataset_id)
                    datasets.append(item)
                snapshot = DocumentDeletionSnapshot(
                    tenant_id=tenant_id, doc_id=doc_id, operation_id=operation_id,
                    versions=tuple(versions), csv_datasets=tuple(datasets),
                )
                await self._close(connection, transaction)
                return snapshot

            doc_id = str(operation["doc_id"])
            versions_cursor = await connection.execute(
                """SELECT doc_version_hash, object_key FROM document_versions
                   WHERE tenant_id = %s AND doc_id = %s ORDER BY doc_version_hash FOR SHARE""",
                (tenant_id, doc_id),
            )
            version_rows = await versions_cursor.fetchall()
            if not version_rows:
                raise ValueError("complete persisted document-version enumeration is required")
            manifest_cursor = await connection.execute(
                """SELECT doc_version_hash, index_version, chunk_ids FROM chunk_manifest
                   WHERE tenant_id = %s AND doc_id = %s
                   ORDER BY doc_version_hash, index_version FOR SHARE""",
                (tenant_id, doc_id),
            )
            manifest_rows = await manifest_cursor.fetchall()
            by_version: dict[str, list[DeletionManifestRecord]] = {}
            object_keys: set[str] = set()
            for row in version_rows:
                version_hash = str(row["doc_version_hash"])
                object_key = str(row["object_key"])
                if not version_hash or not object_key or version_hash in by_version or object_key in object_keys:
                    raise ValueError("document version enumeration contains missing or duplicate identities")
                by_version[version_hash] = []
                object_keys.add(object_key)
            for row in manifest_rows:
                version_hash = str(row["doc_version_hash"])
                index_version = str(row["index_version"])
                if version_hash not in by_version:
                    raise ValueError("manifest references an unenumerated document version")
                chunks = tuple(row["chunk_ids"] or ())
                if not index_version or not chunks or any(not item for item in chunks) or len(set(chunks)) != len(chunks):
                    raise ValueError("persisted manifest is empty or contains invalid chunk IDs")
                if any(m.index_version == index_version for m in by_version[version_hash]):
                    raise ValueError("duplicate persisted document/index manifest identity")
                by_version[version_hash].append(DeletionManifestRecord(
                    doc_version_hash=version_hash,
                    index_version=index_version, chunk_ids=chunks,
                ))
            versions: list[DeletionVersionRecord] = []
            for row in version_rows:
                version_hash, object_key = str(row["doc_version_hash"]), str(row["object_key"])
                if not by_version[version_hash]:
                    raise ValueError("document version has no authoritative chunk manifest; deletion fails closed")
                versions.append(DeletionVersionRecord(
                    doc_version_hash=version_hash, object_key=object_key,
                    manifests=tuple(by_version[version_hash]),
                ))

            datasets_cursor = await connection.execute(
                """SELECT dataset_id, table_name FROM csv_datasets
                   WHERE tenant_id = %s AND doc_id = %s ORDER BY dataset_id FOR SHARE""",
                (tenant_id, doc_id),
            )
            dataset_rows = await datasets_cursor.fetchall()
            datasets: list[DeletionCsvDatasetRecord] = []
            for row in dataset_rows:
                dataset_id, table_name = str(row["dataset_id"]), str(row["table_name"])
                expected_table, expected_view = _csv_dataset_names(tenant_id, dataset_id)
                if table_name != expected_view:
                    raise ValueError("CSV registry contains unexpected generated table identity")
                datasets.append(DeletionCsvDatasetRecord(
                    dataset_id=dataset_id, schema_name="public",
                    table_name=expected_table, view_name=table_name,
                ))
            snapshot = DocumentDeletionSnapshot(
                tenant_id=tenant_id, doc_id=doc_id, operation_id=operation_id,
                versions=tuple(versions), csv_datasets=tuple(datasets),
            )
            payload = {
                "doc_id": doc_id,
                "versions": [{
                    "doc_version_hash": v.doc_version_hash, "object_key": v.object_key,
                    "manifests": [{
                        "doc_version_hash": m.doc_version_hash,
                        "index_version": m.index_version, "chunk_ids": list(m.chunk_ids),
                    } for m in v.manifests],
                } for v in snapshot.versions],
                "csv_datasets": [{
                    "dataset_id": d.dataset_id, "schema_name": d.schema_name,
                    "table_name": d.table_name, "view_name": d.view_name,
                } for d in snapshot.csv_datasets],
            }
            await connection.execute(
                """INSERT INTO document_deletion_snapshots
                   (tenant_id, operation_id, doc_id, snapshot)
                   VALUES (%s, %s, %s, %s::jsonb)""",
                (tenant_id, operation_id, doc_id, json.dumps(payload, sort_keys=True)),
            )
            resources: list[tuple[str, str]] = []
            for version in snapshot.versions:
                for manifest in version.manifests:
                    resources.append(("vectors", f"{version.doc_version_hash}:{manifest.index_version}"))
                resources.append(("object", version.object_key))
            resources.extend(("csv_dataset", dataset.dataset_id) for dataset in snapshot.csv_datasets)
            for resource_type, resource_key in resources:
                await connection.execute(
                    """INSERT INTO document_deletion_resource_progress
                       (tenant_id, operation_id, resource_type, resource_key)
                       VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                    (tenant_id, operation_id, resource_type, resource_key),
                )
            await self._close(connection, transaction)
            return snapshot
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def list_deletion_resource_progress(
        self, *, tenant_id: str, operation_id: str
    ) -> tuple[DeletionResourceProgress, ...]:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """SELECT resource_type, resource_key, completed_at IS NOT NULL AS completed
                   FROM document_deletion_resource_progress
                   WHERE tenant_id = %s AND operation_id = %s
                   ORDER BY resource_type, resource_key""",
                (tenant_id, operation_id),
            )
            rows = await cursor.fetchall()
            result = tuple(DeletionResourceProgress(
                resource_type=str(r["resource_type"]), resource_key=str(r["resource_key"]),
                completed=bool(r["completed"]),
            ) for r in rows)
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def delete_csv_dataset_resource_atomic(
        self, *, tenant_id: str, operation_id: str, dataset_id: str
    ) -> DeletionResourceProgress:
        """Drop one snapshot-owned CSV dataset and persist its progress atomically."""
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            op_cursor = await connection.execute(
                """SELECT state FROM document_deletion_operations
                   WHERE tenant_id = %s AND operation_id = %s FOR UPDATE""",
                (tenant_id, operation_id),
            )
            operation = await op_cursor.fetchone()
            if operation is None or str(operation["state"]) != "DELETING":
                raise KeyError("active deletion operation not found")
            snapshot_cursor = await connection.execute(
                """SELECT snapshot FROM document_deletion_snapshots
                   WHERE tenant_id = %s AND operation_id = %s FOR SHARE""",
                (tenant_id, operation_id),
            )
            saved = await snapshot_cursor.fetchone()
            if saved is None:
                raise ValueError("immutable deletion snapshot is required")
            raw = saved["snapshot"]
            payload = raw if isinstance(raw, dict) else json.loads(raw)
            matches = [d for d in payload["csv_datasets"] if d["dataset_id"] == dataset_id]
            if len(matches) != 1:
                raise KeyError("CSV dataset is not present exactly once in the immutable snapshot")
            item = matches[0]
            expected_table, expected_view = _csv_dataset_names(tenant_id, dataset_id)
            if item["schema_name"] != "public" or item["table_name"] != expected_table or item["view_name"] != expected_view:
                raise ValueError("snapshot contains unexpected generated CSV identifiers")
            progress_cursor = await connection.execute(
                """SELECT completed_at FROM document_deletion_resource_progress
                   WHERE tenant_id = %s AND operation_id = %s
                     AND resource_type = 'csv_dataset' AND resource_key = %s FOR UPDATE""",
                (tenant_id, operation_id, dataset_id),
            )
            progress = await progress_cursor.fetchone()
            if progress is None:
                raise KeyError("CSV dataset progress key is missing")
            if progress["completed_at"] is None:
                registry_cursor = await connection.execute(
                    """SELECT table_name FROM csv_datasets
                       WHERE tenant_id = %s AND doc_id = %s AND dataset_id = %s FOR UPDATE""",
                    (tenant_id, payload["doc_id"], dataset_id),
                )
                registry = await registry_cursor.fetchone()
                if registry is None or str(registry["table_name"]) != expected_view:
                    raise ValueError("CSV registry does not match immutable snapshot")
                await connection.execute(sql.SQL("DROP VIEW IF EXISTS {}").format(
                    sql.Identifier("public", expected_view)))
                await connection.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(
                    sql.Identifier("public", expected_table)))
                await connection.execute(
                    "DELETE FROM csv_datasets WHERE tenant_id = %s AND dataset_id = %s",
                    (tenant_id, dataset_id),
                )
                await connection.execute(
                    """UPDATE document_deletion_resource_progress SET completed_at = now()
                       WHERE tenant_id = %s AND operation_id = %s
                         AND resource_type = 'csv_dataset' AND resource_key = %s""",
                    (tenant_id, operation_id, dataset_id),
                )
            result = DeletionResourceProgress(
                resource_type="csv_dataset", resource_key=dataset_id, completed=True)
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def record_deletion_resource_completed(
        self, *, tenant_id: str, operation_id: str,
        resource_type: DeletionResourceType, resource_key: str,
    ) -> DeletionResourceProgress:
        if resource_type not in {"vectors", "object"} or not resource_key:
            raise ValueError("generic deletion progress is restricted to vectors/object; CSV must use atomic cleanup")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """UPDATE document_deletion_resource_progress
                   SET completed_at = COALESCE(completed_at, now())
                   WHERE tenant_id = %s AND operation_id = %s
                     AND resource_type = %s AND resource_key = %s
                     AND EXISTS (
                       SELECT 1 FROM document_deletion_operations o
                       WHERE o.tenant_id = %s AND o.operation_id = %s AND o.state = 'DELETING'
                     )
                   RETURNING resource_type, resource_key, completed_at IS NOT NULL AS completed""",
                (tenant_id, operation_id, resource_type, resource_key, tenant_id, operation_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("active deletion resource was not present in the immutable snapshot")
            result = DeletionResourceProgress(
                resource_type=str(row["resource_type"]), resource_key=str(row["resource_key"]),
                completed=bool(row["completed"]),
            )
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def load_deletion_context(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionContext:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT o.doc_id, d.source_type, v.doc_version_hash, v.object_key,
                       m.chunk_ids
                FROM document_deletion_operations o
                JOIN documents d ON d.tenant_id = o.tenant_id AND d.doc_id = o.doc_id
                LEFT JOIN document_versions v
                  ON v.tenant_id = d.tenant_id
                 AND v.doc_id = d.doc_id
                 AND v.doc_version_hash = d.current_version_hash
                LEFT JOIN LATERAL (
                    SELECT array_agg(DISTINCT chunks.chunk_id ORDER BY chunks.chunk_id) AS chunk_ids
                    FROM chunk_manifest cm
                    CROSS JOIN LATERAL unnest(cm.chunk_ids) AS chunks(chunk_id)
                    WHERE cm.tenant_id = o.tenant_id AND cm.doc_id = o.doc_id
                      AND cm.doc_version_hash = v.doc_version_hash
                ) m ON true
                WHERE o.tenant_id = %s AND o.operation_id = %s
                  AND o.state <> 'DELETED'
                """,
                (tenant_id, operation_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("deletion operation not found")
            if row.get("doc_version_hash") is None or row.get("object_key") is None:
                raise DocumentVersionUnavailable("document current version is unresolved")
            chunk_ids = tuple(row["chunk_ids"] or ())
            if not chunk_ids or any(not item for item in chunk_ids) or len(set(chunk_ids)) != len(chunk_ids):
                raise ValueError("complete persisted chunk manifest is required before deletion")
            dataset_cursor = await connection.execute(
                """
                SELECT dataset_id, table_name
                FROM csv_datasets
                WHERE tenant_id = %s AND doc_id = %s
                """,
                (tenant_id, row["doc_id"]),
            )
            dataset = await dataset_cursor.fetchone()
            dataset_id = str(dataset["dataset_id"]) if dataset else None
            view_name = str(dataset["table_name"]) if dataset else None
            if str(row["source_type"]) == SourceType.CSV.value:
                if dataset is None:
                    raise ValueError("persisted CSV dataset registry is required before deletion")
                expected_digest = hashlib.sha256(
                    f"{tenant_id}\0{dataset_id}".encode("utf-8")
                ).hexdigest()[:24]
                if view_name != f"csv_dataset_{expected_digest}":
                    raise ValueError("CSV registry contains unexpected generated table identity")
            result = DeletionContext(
                tenant_id=tenant_id,
                doc_id=str(row["doc_id"]),
                source_type=SourceType(str(row["source_type"])),
                doc_version_hash=str(row["doc_version_hash"]),
                object_key=str(row["object_key"]),
                chunk_ids=chunk_ids,
                dataset_id=dataset_id,
                table_name=view_name,
                view_name=view_name,
            )
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def delete_csv_dataset_atomic(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionProgress:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            op_cursor = await connection.execute(
                """
                SELECT o.operation_id, o.tenant_id, o.doc_id, o.idempotency_key, o.state,
                       o.vectors_deleted, o.csv_dataset_deleted, o.object_deleted, o.last_error,
                       d.source_type
                FROM document_deletion_operations o
                JOIN documents d ON d.tenant_id = o.tenant_id AND d.doc_id = o.doc_id
                WHERE o.tenant_id = %s AND o.operation_id = %s FOR UPDATE OF o
                """,
                (tenant_id, operation_id),
            )
            operation = await op_cursor.fetchone()
            if operation is None:
                raise KeyError("deletion operation not found")
            if bool(operation["csv_dataset_deleted"]):
                result = self._deletion_progress(operation)
                await self._close(connection, transaction)
                return result
            if str(operation["state"]) != "DELETING":
                raise ValueError("deletion operation must be active before CSV cleanup")
            registry_cursor = await connection.execute(
                """
                SELECT dataset_id, table_name
                FROM csv_datasets WHERE tenant_id = %s AND doc_id = %s
                FOR UPDATE
                """,
                (tenant_id, operation["doc_id"]),
            )
            registry = await registry_cursor.fetchone()
            if operation["source_type"] == SourceType.CSV.value and registry is None:
                raise ValueError("CSV dataset registry is required for atomic deletion")
            if registry is not None:
                dataset_id = str(registry["dataset_id"])
                expected_digest = hashlib.sha256(
                    f"{tenant_id}\0{dataset_id}".encode("utf-8")
                ).hexdigest()[:24]
                expected_base = f"csv_data_{expected_digest}"
                expected_view = f"csv_dataset_{expected_digest}"
                if str(registry["table_name"]) != expected_view:
                    raise ValueError("CSV registry contains unexpected generated table identity")
                await connection.execute(
                    sql.SQL("DROP VIEW IF EXISTS {}").format(
                        sql.Identifier("public", expected_view)
                    )
                )
                await connection.execute(
                    sql.SQL("DROP TABLE IF EXISTS {}").format(
                        sql.Identifier("public", expected_base)
                    )
                )
                # Dropping the base table also removes its generated RLS policy.
                await connection.execute(
                    "DELETE FROM csv_datasets WHERE tenant_id = %s AND dataset_id = %s",
                    (tenant_id, dataset_id),
                )
            updated = await connection.execute(
                """
                UPDATE document_deletion_operations
                SET csv_dataset_deleted = true, last_error = NULL, updated_at = now()
                WHERE tenant_id = %s AND operation_id = %s
                RETURNING operation_id, tenant_id, doc_id, idempotency_key, state,
                          vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                """,
                (tenant_id, operation_id),
            )
            result = self._deletion_progress(await updated.fetchone())
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def record_deletion_step(
        self, *, tenant_id: str, operation_id: str, step: DeletionStep
    ) -> DeletionProgress:
        columns = {
            "vectors": "vectors_deleted",
            "csv_dataset": "csv_dataset_deleted",
            "object": "object_deleted",
        }
        column = columns.get(step)
        if column is None or step == "csv_dataset":
            raise ValueError("CSV deletion must use delete_csv_dataset_atomic")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                f"""
                UPDATE document_deletion_operations
                SET {column} = true, last_error = NULL, updated_at = now()
                WHERE tenant_id = %s AND operation_id = %s AND state = 'DELETING'
                RETURNING operation_id, tenant_id, doc_id, idempotency_key, state,
                          vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                """,
                (tenant_id, operation_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("active deletion operation not found")
            result = self._deletion_progress(row)
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def fail_deletion(
        self, *, tenant_id: str, operation_id: str, error: str
    ) -> DeletionProgress:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            document_cursor = await connection.execute(
                """
                SELECT d.status
                FROM document_deletion_operations o
                JOIN documents d ON d.tenant_id = o.tenant_id AND d.doc_id = o.doc_id
                WHERE o.tenant_id = %s AND o.operation_id = %s
                FOR UPDATE OF o, d
                """,
                (tenant_id, operation_id),
            )
            document = await document_cursor.fetchone()
            if document is None:
                raise KeyError("deletion operation not found")
            if str(document["status"]) != IngestStatus.DELETING.value:
                raise ValueError("document must remain DELETING while deletion is retryable")
            cursor = await connection.execute(
                """
                UPDATE document_deletion_operations
                SET state = 'RETRYABLE', last_error = %s, updated_at = now()
                WHERE tenant_id = %s AND operation_id = %s AND state = 'DELETING'
                RETURNING operation_id, tenant_id, doc_id, idempotency_key, state,
                          vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                """,
                (error[:2000], tenant_id, operation_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("active deletion operation not found")
            result = self._deletion_progress(row)
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def complete_deletion(
        self, *, tenant_id: str, operation_id: str
    ) -> DeletionProgress:
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT operation_id, tenant_id, doc_id, idempotency_key, state,
                       vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                FROM document_deletion_operations
                WHERE tenant_id = %s AND operation_id = %s FOR UPDATE
                """,
                (tenant_id, operation_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("deletion operation not found")
            if str(row["state"]) == "DELETED":
                result = self._deletion_progress(row)
                await self._close(connection, transaction)
                return result
            if str(row["state"]) != "DELETING":
                raise ValueError("deletion operation must be active before completion")
            snapshot_cursor = await connection.execute(
                """SELECT 1 FROM document_deletion_snapshots
                   WHERE tenant_id = %s AND operation_id = %s""",
                (tenant_id, operation_id),
            )
            has_snapshot = await snapshot_cursor.fetchone() is not None
            if has_snapshot:
                progress_cursor = await connection.execute(
                    """SELECT count(*) AS total,
                              count(*) FILTER (WHERE completed_at IS NOT NULL) AS completed
                       FROM document_deletion_resource_progress
                       WHERE tenant_id = %s AND operation_id = %s""",
                    (tenant_id, operation_id),
                )
                resource_counts = await progress_cursor.fetchone()
                total = int(resource_counts["total"])
                completed = int(resource_counts["completed"])
                if total == 0 or completed != total:
                    raise ValueError("every immutable snapshot resource must be durably completed")
                await connection.execute(
                    """UPDATE document_deletion_operations
                       SET vectors_deleted = true, object_deleted = true,
                           csv_dataset_deleted = true
                       WHERE tenant_id = %s AND operation_id = %s""",
                    (tenant_id, operation_id),
                )
            elif not bool(row["vectors_deleted"]) or not bool(row["object_deleted"]):
                raise ValueError("vector and object deletion steps must be complete")
            source_cursor = await connection.execute(
                "SELECT source_type FROM documents WHERE tenant_id = %s AND doc_id = %s",
                (tenant_id, row["doc_id"]),
            )
            source = await source_cursor.fetchone()
            if source is None:
                raise KeyError("document not found")
            if source["source_type"] == SourceType.CSV.value and not bool(row["csv_dataset_deleted"]):
                raise ValueError("CSV dataset deletion step must be complete")
            await connection.execute(
                """
                UPDATE document_deletion_operations
                SET state = 'DELETED', last_error = NULL, updated_at = now()
                WHERE tenant_id = %s AND operation_id = %s
                """,
                (tenant_id, operation_id),
            )
            document_update = await connection.execute(
                """
                UPDATE documents SET status = 'DELETED', updated_at = now()
                WHERE tenant_id = %s AND doc_id = %s AND status = 'DELETING'
                RETURNING doc_id
                """,
                (tenant_id, row["doc_id"]),
            )
            if await document_update.fetchone() is None:
                # Roll back the operation-state update too: an operation must never
                # report DELETED while its document row remains in another state.
                raise ValueError("document must remain DELETING until deletion completes")
            final_cursor = await connection.execute(
                """
                SELECT operation_id, tenant_id, doc_id, idempotency_key, state,
                       vectors_deleted, csv_dataset_deleted, object_deleted, last_error
                FROM document_deletion_operations
                WHERE tenant_id = %s AND operation_id = %s
                """,
                (tenant_id, operation_id),
            )
            result = self._deletion_progress(await final_cursor.fetchone())
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def list_chunk_manifests(
        self, tenant_id: str, doc_id: str
    ) -> tuple[ChunkManifestRecord, ...]:
        """Return only exact manifests for one tenant/document under forced RLS."""
        if not doc_id:
            raise ValueError("doc_id is required")
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT tenant_id, doc_id, doc_version_hash, index_version, chunk_ids
                FROM chunk_manifest
                WHERE tenant_id = %s AND doc_id = %s
                ORDER BY doc_version_hash, index_version
                """,
                (tenant_id, doc_id),
            )
            rows = await cursor.fetchall()
            result = tuple(
                ChunkManifestRecord(
                    tenant_id=str(row["tenant_id"]),
                    doc_id=str(row["doc_id"]),
                    doc_version_hash=str(row["doc_version_hash"]),
                    index_version=str(row["index_version"]),
                    chunk_ids=tuple(row["chunk_ids"] or ()),
                )
                for row in rows
            )
            await self._close(connection, transaction)
            return result
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

    async def complete_ingest(
        self,
        tenant_id: str,
        doc_id: str,
        event_id: str,
        doc_version_hash: str,
        index_version: str,
        chunk_ids: Sequence[str],
    ) -> IngestCompletionResult:
        """Atomically persist a complete manifest and mark the exact ingest INDEXED.

        Vector upsert is performed by the worker before this method. This transaction
        contains database state only; external vector cleanup and SQS acknowledgement
        remain the worker's responsibility after commit.
        """
        normalized = tuple(chunk_ids)
        if not all((tenant_id, doc_id, event_id, doc_version_hash, index_version)):
            raise ValueError(
                "tenant, document, event, version and index identities are required"
            )
        if not normalized or any(not chunk_id for chunk_id in normalized):
            raise ValueError("chunk_ids must be non-empty")
        if len(set(normalized)) != len(normalized):
            raise ValueError("chunk_ids must be unique")

        eligible = (
            IngestStatus.QUEUED.value,
            IngestStatus.PARSING.value,
            IngestStatus.CHUNKING.value,
            IngestStatus.EMBEDDING.value,
            IngestStatus.INDEXED.value,
        )
        connection, transaction = await self._tenant_connection(tenant_id)
        try:
            cursor = await connection.execute(
                """
                SELECT d.status AS document_status,
                       v.status AS version_status,
                       j.state AS job_status,
                       j.doc_version_hash AS job_version_hash,
                       j.index_version AS job_index_version
                FROM documents d
                JOIN document_versions v
                  ON v.tenant_id = d.tenant_id AND v.doc_id = d.doc_id
                JOIN ingest_jobs j
                  ON j.tenant_id = d.tenant_id AND j.doc_id = d.doc_id
                WHERE d.tenant_id = %s AND d.doc_id = %s
                  AND v.doc_version_hash = %s
                  AND j.event_id = %s
                FOR UPDATE OF d, v, j
                """,
                (tenant_id, doc_id, doc_version_hash, event_id),
            )
            row = await cursor.fetchone()
            if row is None:
                raise KeyError("exact document, version and ingest event were not found")
            if str(row["job_version_hash"] or "") != doc_version_hash:
                raise ValueError("ingest event is not bound to the requested document version")
            if str(row["job_index_version"] or "") != index_version:
                raise ValueError("ingest event is not bound to the requested index version")

            statuses = (
                str(row["document_status"]),
                str(row["version_status"]),
                str(row["job_status"]),
            )
            if any(
                status in {IngestStatus.DELETING.value, IngestStatus.DELETED.value}
                for status in statuses
            ):
                raise ValueError("cannot complete ingest while document/version is deleting")
            if any(status not in eligible for status in statuses):
                raise ValueError("document, version or job is not eligible for INDEXED completion")

            manifest_cursor = await connection.execute(
                """
                SELECT tenant_id, doc_id, doc_version_hash, index_version, chunk_ids
                FROM chunk_manifest
                WHERE tenant_id = %s AND doc_id = %s
                  AND doc_version_hash = %s AND index_version = %s
                FOR UPDATE
                """,
                (tenant_id, doc_id, doc_version_hash, index_version),
            )
            existing = await manifest_cursor.fetchone()
            if (
                existing is not None
                and tuple(existing["chunk_ids"] or ()) != normalized
            ):
                raise ValueError("conflicting manifest replay for the same document/index version")

            all_indexed = all(status == IngestStatus.INDEXED.value for status in statuses)
            if all_indexed:
                if existing is None:
                    raise ValueError("indexed lifecycle is missing its durable chunk manifest")
                record = ChunkManifestRecord(
                    tenant_id=tenant_id,
                    doc_id=doc_id,
                    doc_version_hash=doc_version_hash,
                    index_version=index_version,
                    chunk_ids=normalized,
                )
                await self._close(connection, transaction)
                return IngestCompletionResult(manifest=record, already_completed=True)

            if any(status == IngestStatus.INDEXED.value for status in statuses):
                raise ValueError("document/version/job lifecycle is partially INDEXED")

            if existing is None:
                await connection.execute(
                    """
                    INSERT INTO chunk_manifest (
                        tenant_id, doc_id, doc_version_hash, index_version, chunk_ids
                    ) VALUES (%s, %s, %s, %s, %s)
                    """,
                    (tenant_id, doc_id, doc_version_hash, index_version, list(normalized)),
                )

            document_update = await connection.execute(
                """
                UPDATE documents SET status = 'INDEXED', updated_at = now()
                WHERE tenant_id = %s AND doc_id = %s AND status = ANY(%s)
                RETURNING doc_id
                """,
                (tenant_id, doc_id, list(eligible)),
            )
            if await document_update.fetchone() is None:
                raise ValueError("document status changed before INDEXED completion")

            version_update = await connection.execute(
                """
                UPDATE document_versions SET status = 'INDEXED'
                WHERE tenant_id = %s AND doc_id = %s AND doc_version_hash = %s
                  AND status = ANY(%s)
                RETURNING doc_version_hash
                """,
                (tenant_id, doc_id, doc_version_hash, list(eligible)),
            )
            if await version_update.fetchone() is None:
                raise ValueError("document version status changed before INDEXED completion")

            job_update = await connection.execute(
                """
                UPDATE ingest_jobs SET state = 'INDEXED', updated_at = now()
                WHERE tenant_id = %s AND doc_id = %s AND event_id = %s
                  AND doc_version_hash = %s AND index_version = %s
                  AND state = ANY(%s)
                RETURNING event_id
                """,
                (tenant_id, doc_id, event_id, doc_version_hash, index_version, list(eligible)),
            )
            if await job_update.fetchone() is None:
                raise ValueError("ingest job status changed before INDEXED completion")

            record = ChunkManifestRecord(
                tenant_id=tenant_id,
                doc_id=doc_id,
                doc_version_hash=doc_version_hash,
                index_version=index_version,
                chunk_ids=normalized,
            )
            await self._close(connection, transaction)
            return IngestCompletionResult(manifest=record, already_completed=False)
        except BaseException as exc:
            await self._close(connection, transaction, exc)
            raise

