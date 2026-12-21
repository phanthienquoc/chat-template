"""Tenant-scoped document upload and ingestion registration."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import UploadRequest, UploadUrl
from rag_contracts.ports.interfaces import JobQueue, ObjectStore


@dataclass(slots=True)
class DocumentRecord:
    tenant_id: str
    document_id: str
    owner_id: str
    filename: str
    source_type: SourceType
    object_key: str
    checksum_sha256: str
    status: IngestStatus = IngestStatus.UPLOADED
    event_id: str | None = None


class DocumentService:
    def __init__(
        self,
        *,
        object_store: ObjectStore,
        job_queue: JobQueue,
        bucket: str,
        upload_ttl_seconds: int = 900,
    ) -> None:
        if not bucket:
            raise ValueError("bucket is required")
        if not 1 <= upload_ttl_seconds <= 3600:
            raise ValueError("upload_ttl_seconds must be between 1 and 3600")
        self.object_store = object_store
        self.job_queue = job_queue
        self.bucket = bucket
        self.upload_ttl_seconds = upload_ttl_seconds
        self.documents: dict[tuple[str, str], DocumentRecord] = {}
        self._idempotency: dict[str, str] = {}
        self._jobs: dict[str, IngestJob] = {}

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
            expires_in=self.upload_ttl_seconds,
        )
        self.documents[(tenant.tenant_id, document_id)] = DocumentRecord(
            tenant_id=tenant.tenant_id,
            document_id=document_id,
            owner_id=tenant.subject,
            filename=filename,
            source_type=source_type,
            object_key=object_key,
            checksum_sha256=request.checksum_sha256.lower(),
        )
        return UploadUrl(
            document_id=document_id,
            upload_url=upload_url,
            object_key=object_key,
            expires_in_seconds=self.upload_ttl_seconds,
        )

    async def complete_upload(self, document_id: str, *, tenant: TenantContext) -> IngestJob:
        record = self.documents.get((tenant.tenant_id, document_id))
        if record is None:
            raise KeyError("document not found")
        if record.owner_id != tenant.subject:
            raise PermissionError("only the document owner can complete this upload")
        if record.event_id:
            return self._jobs[record.event_id]
        version_hash = record.checksum_sha256
        idempotency_key = f"{tenant.tenant_id}:{document_id}:{version_hash}:v1"
        event_id = f"evt_{uuid4().hex}"
        job = IngestJob(
            event_id=event_id,
            idempotency_key=idempotency_key,
            tenant_id=tenant.tenant_id,
            doc_id=document_id,
            source_type=record.source_type,
            s3_uri=f"s3://{self.bucket}/{record.object_key}",
            schema_version="v1",
            acl_version=tenant.acl_version,
            attempt=1,
        )
        await self.job_queue.publish(job)
        record.status = IngestStatus.QUEUED
        record.event_id = event_id
        self._idempotency[idempotency_key] = event_id
        self._jobs[event_id] = job
        return job

    def get_status(self, document_id: str, *, tenant: TenantContext) -> IngestStatus:
        record = self.documents.get((tenant.tenant_id, document_id))
        if record is None:
            raise KeyError("document not found")
        return record.status
