"""Tenant-scoped document upload and durable ingestion registration."""

from __future__ import annotations

import base64
from uuid import uuid4

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate, DocumentIngestContext, UploadRequest, UploadUrl
from rag_contracts.mcp_http import (
    AccessibleSource,
    AccessibleSourcesResponse,
    CsvColumn,
    CsvSchemaResponse,
    DocumentMetadataResponse,
)
from rag_contracts.ports.document_repository import DocumentCreate, DocumentRepository
from rag_contracts.ports.interfaces import AclSnapshot, JobQueue, ObjectStore
from rag_contracts.ports.errors import ProviderUnavailable


class DocumentPageUnavailable(RuntimeError):
    """No approved durable page-content source is available (QA-0032)."""


class DocumentService:
    """Application service; PostgreSQL repository is the sole durable authority."""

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

    async def complete_upload(self, document_id: str, *, tenant: TenantContext) -> IngestJob:
        snapshot = await self.repository.get_document(tenant.tenant_id, document_id)
        if snapshot is None:
            raise KeyError("document not found")
        if snapshot.owner_id != tenant.subject and "rag:admin" not in tenant.scopes:
            raise PermissionError("only the document owner or tenant admin can complete upload")

        object_info = await self.object_store.head(snapshot.object_key)
        if object_info.size_bytes != snapshot.size_bytes:
            raise ValueError("uploaded object size does not match the declared size")
        if object_info.checksum_sha256.lower() != snapshot.checksum_sha256.lower():
            raise ValueError("uploaded object checksum does not match the declared SHA-256")

        index_version = await self.repository.get_active_index(tenant.tenant_id)
        job = await self.repository.complete_upload(
            tenant=tenant,
            doc_id=document_id,
            schema_version="v1",
            index_version=index_version,
            s3_uri=f"s3://{self.bucket}/{snapshot.object_key}",
            expected_size_bytes=snapshot.size_bytes,
            expected_checksum_sha256=snapshot.checksum_sha256,
        )

        # PostgreSQL commits job + outbox atomically. Publish only claimed ingest
        # events after commit; never publish ACL events from this dispatcher.
        claimed = await self.repository.claim_outbox(
            tenant_id=tenant.tenant_id,
            event_type="document.ingest.requested",
            worker_id=self._outbox_worker_id,
            limit=100,
            lease_seconds=60,
        )
        for record in claimed:
            try:
                queued_job = IngestJob.model_validate(record.payload)
                await self.job_queue.publish(queued_job)
            except Exception as exc:
                await self.repository.release_outbox(
                    tenant_id=record.tenant_id,
                    event_id=record.event_id,
                    worker_id=self._outbox_worker_id,
                    error="queue publish failed",
                )
                raise ProviderUnavailable("ingest queue is unavailable") from exc
            delivered = await self.repository.mark_outbox_delivered(
                tenant_id=record.tenant_id,
                event_id=record.event_id,
                worker_id=self._outbox_worker_id,
            )
            if not delivered:
                # A lost/expired lease is not acknowledged. Queue delivery is
                # idempotent by event_id and the durable outbox remains retryable.
                continue
        return job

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

    async def can_access(self, tenant_id: str, principal_id: str, document_id: str) -> bool:
        return await self.repository.can_access(tenant_id, principal_id, document_id)

    async def list_accessible_sources(
        self, tenant_id: str, principal_id: str, *, source_type: SourceType | None = None
    ) -> AccessibleSourcesResponse:
        if not tenant_id or not principal_id:
            raise ValueError("verified tenant and principal are required")
        listing = await self.repository.list_documents(
            tenant_id, source_type=source_type, limit=500
        )
        accessible: list[AccessibleSource] = []
        for document in listing.documents:
            if await self.repository.can_access(tenant_id, principal_id, document.doc_id):
                accessible.append(
                    AccessibleSource(
                        source_id=document.doc_id,
                        source_type=document.source_type.value,
                        display_name=document.filename,
                        status=document.status.value,
                    )
                )
        return AccessibleSourcesResponse(
            sources=tuple(accessible[:500]),
            truncated=listing.truncated,
        )

    async def get_document_metadata(
        self, tenant_id: str, principal_id: str, doc_id: str
    ) -> DocumentMetadataResponse:
        document = await self.repository.get_document(tenant_id, doc_id)
        if document is None or not await self.repository.can_access(
            tenant_id, principal_id, doc_id
        ):
            raise KeyError("document not found")
        content_type = (
            "application/pdf" if document.source_type is SourceType.PDF else "text/csv"
        )
        return DocumentMetadataResponse(
            doc_id=document.doc_id,
            filename=document.filename,
            content_type=content_type,
            status=document.status.value,
            page_count=None,
            version_hash=document.doc_version_hash,
        )

    async def get_csv_schema(
        self, tenant_id: str, principal_id: str, dataset_id: str
    ) -> CsvSchemaResponse:
        snapshot = await self.repository.get_csv_schema(tenant_id, dataset_id)
        if snapshot is None or not await self.repository.can_access(
            tenant_id, principal_id, snapshot.doc_id
        ):
            raise KeyError("dataset not found")
        return CsvSchemaResponse(
            dataset_id=snapshot.dataset_id,
            columns=tuple(
                CsvColumn(
                    name=column.name,
                    data_type=column.data_type,
                    nullable=column.nullable,
                    masked=column.masked,
                )
                for column in snapshot.columns
            ),
            truncated=snapshot.truncated,
        )

    async def authorize_document_page(
        self, tenant_id: str, principal_id: str, doc_id: str, page_number: int
    ) -> None:
        if page_number < 1:
            raise ValueError("page_number must be >= 1")
        document = await self.repository.get_document(tenant_id, doc_id)
        if document is None or not await self.repository.can_access(
            tenant_id, principal_id, doc_id
        ):
            raise KeyError("document not found")
        # QA-0032 explicitly forbids synthesizing page content from S3/vector data.
        raise DocumentPageUnavailable("persisted document page source is not approved")

    async def get_ingest_context(
        self, tenant_id: str, document_id: str
    ) -> DocumentIngestContext:
        return await self.repository.get_ingest_context(tenant_id, document_id)

    async def get_status(self, document_id: str, *, tenant: TenantContext) -> IngestStatus:
        allowed = await self.repository.can_access(
            tenant.tenant_id, tenant.subject, document_id
        )
        if not allowed:
            raise KeyError("document not found")
        return await self.repository.get_status(tenant.tenant_id, document_id)
