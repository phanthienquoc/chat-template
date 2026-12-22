"""Tenant-scoped document service backed by the durable repository port."""

from __future__ import annotations

import base64
from uuid import uuid4

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import (
    AclUpdate, DocumentIngestContext, UploadRequest, UploadUrl,
)
from rag_contracts.ports.document_repository import DocumentCreate, DocumentRepository
from rag_contracts.ports.interfaces import AclSnapshot, JobQueue, ObjectStore


class DocumentService:
    def __init__(
        self,
        *,
        object_store: ObjectStore,
        job_queue: JobQueue,
        repository: DocumentRepository,
        bucket: str,
        upload_ttl_seconds: int = 900,
    ) -> None:
        if not bucket:
            raise ValueError("bucket is required")
        if not 1 <= upload_ttl_seconds <= 3600:
            raise ValueError("upload_ttl_seconds must be between 1 and 3600")
        self.object_store = object_store
        self.job_queue = job_queue
        self.repository = repository
        self.bucket = bucket
        self.upload_ttl_seconds = upload_ttl_seconds
        self._outbox_worker_id = f"doc-service-{uuid4().hex}"

    async def create_upload(
        self, request: UploadRequest, *, tenant: TenantContext
    ) -> UploadUrl:
        filename = request.filename.replace("\\", "/")
        if filename in {"", ".", ".."} or "/" in filename:
            raise ValueError("filename must be a plain file name without path separators")
        extension = ".pdf" if request.content_type == "application/pdf" else ".csv"
        if not filename.lower().endswith(extension):
            raise ValueError(f"filename must end with {extension}")
        source_type = SourceType.PDF if extension == ".pdf" else SourceType.CSV
        document_id = f"doc_{uuid4().hex}"
        object_key = f"{tenant.tenant_id}/{document_id}/{filename}"
        upload_url = await self.object_store.create_upload_url(
            object_key,
            content_type=request.content_type,
            content_length=request.size_bytes,
            checksum_sha256=request.checksum_sha256.lower(),
            expires_in=self.upload_ttl_seconds,
        )
        # The URL is only returned after durable document/version/owner-ACL commit.
        await self.repository.create_document(
            DocumentCreate(
                tenant_id=tenant.tenant_id,
                doc_id=document_id,
                owner_id=tenant.subject,
                filename=filename,
                source_type=source_type,
                object_key=object_key,
                checksum_sha256=request.checksum_sha256.lower(),
                size_bytes=request.size_bytes,
            )
        )
        return UploadUrl(
            document_id=document_id,
            upload_url=upload_url,
            object_key=object_key,
            expires_in_seconds=self.upload_ttl_seconds,
            required_headers={
                "Content-Type": request.content_type,
                "Content-Length": str(request.size_bytes),
                "x-amz-checksum-sha256": base64.b64encode(
                    bytes.fromhex(request.checksum_sha256)
                ).decode("ascii"),
            },
        )

    async def complete_upload(
        self, document_id: str, *, tenant: TenantContext
    ) -> IngestJob:
        record = await self.repository.get_document(tenant.tenant_id, document_id)
        if record is None:
            raise KeyError("document not found")
        if record.owner_id != tenant.subject and "rag:admin" not in tenant.scopes:
            raise PermissionError("only the document owner or tenant admin can complete upload")
        object_info = await self.object_store.head(record.object_key)
        if object_info.size_bytes != record.size_bytes:
            raise ValueError("uploaded object size does not match the declared size")
        if object_info.checksum_sha256 is None or (
            object_info.checksum_sha256.lower() != record.checksum_sha256.lower()
        ):
            raise ValueError("uploaded object checksum does not match the declared SHA-256")

        job = await self.repository.complete_upload(
            tenant=tenant,
            doc_id=document_id,
            schema_version="v1",
            index_version=await self.repository.get_active_index(tenant.tenant_id),
            s3_uri=f"s3://{self.bucket}/{record.object_key}",
            expected_size_bytes=record.size_bytes,
            expected_checksum_sha256=record.checksum_sha256,
        )
        # Publish only after PostgreSQL committed job + outbox. The durable outbox
        # remains the retry source if queue publication fails or the process exits.
        await self._publish_pending_ingest_events(tenant.tenant_id)
        return job

    async def _publish_pending_ingest_events(self, tenant_id: str) -> None:
        records = await self.repository.claim_outbox(
            tenant_id=tenant_id, worker_id=self._outbox_worker_id,
            limit=100, lease_seconds=60,
        )
        for record in records:
            if record.event_type != "document.ingest.requested":
                await self.repository.release_outbox(
                    tenant_id=tenant_id, event_id=record.event_id,
                    worker_id=self._outbox_worker_id,
                    error="event type is handled by a different dispatcher",
                )
                continue
            try:
                job = IngestJob.model_validate(record.payload)
                await self.job_queue.publish(job)
            except Exception as exc:
                await self.repository.release_outbox(
                    tenant_id=tenant_id, event_id=record.event_id,
                    worker_id=self._outbox_worker_id, error=type(exc).__name__,
                )
                raise
            acknowledged = await self.repository.mark_outbox_delivered(
                tenant_id=tenant_id, event_id=record.event_id,
                worker_id=self._outbox_worker_id,
            )
            if not acknowledged:
                raise RuntimeError("outbox lease expired before acknowledgement")

    async def update_acl(
        self, document_id: str, update: AclUpdate, *, tenant: TenantContext
    ) -> tuple[int, int]:
        return await self.repository.update_acl(
            tenant=tenant, doc_id=document_id, update=update
        )

    async def set_principal_groups(
        self, tenant_id: str, principal_id: str, groups: tuple[str, ...]
    ) -> int:
        return await self.repository.set_principal_groups(
            tenant_id=tenant_id, principal_id=principal_id, groups=groups
        )

    async def resolve_acl(self, tenant_id: str, principal_id: str) -> AclSnapshot:
        groups, acl_version = await self.repository.resolve_acl(tenant_id, principal_id)
        return AclSnapshot(groups=groups, acl_version=acl_version)

    async def can_access(
        self, tenant_id: str, principal_id: str, document_id: str
    ) -> bool:
        return await self.repository.can_access(tenant_id, principal_id, document_id)

    async def get_ingest_context(
        self, tenant_id: str, document_id: str
    ) -> DocumentIngestContext:
        return await self.repository.get_ingest_context(tenant_id, document_id)

    async def get_status(
        self, document_id: str, *, tenant: TenantContext
    ) -> IngestStatus:
        if not await self.repository.can_access(
            tenant.tenant_id, tenant.subject, document_id
        ):
            raise KeyError("document not found")
        return await self.repository.get_status(tenant.tenant_id, document_id)
