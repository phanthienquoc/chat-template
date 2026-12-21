"""Tenant-scoped document upload and ingestion registration."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from uuid import uuid4

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate, DocumentIngestContext, UploadRequest, UploadUrl
from rag_contracts.ports.interfaces import (
    AclSnapshot, DocumentRepository, JobQueue, ObjectStore, TenantConfigStore,
)


@dataclass(slots=True)
class DocumentRecord:
    tenant_id: str
    document_id: str
    owner_id: str
    filename: str
    source_type: SourceType
    object_key: str
    checksum_sha256: str
    size_bytes: int
    status: IngestStatus = IngestStatus.UPLOADED
    event_id: str | None = None
    visibility: str = "private"
    allowed_users: tuple[str, ...] = ()
    allowed_groups: tuple[str, ...] = ()
    classification: str = "internal"


class DocumentService:
    def __init__(
        self,
        *,
        object_store: ObjectStore,
        job_queue: JobQueue,
        bucket: str,
        upload_ttl_seconds: int = 900,
        tenant_config: TenantConfigStore | None = None,
        repository: DocumentRepository | None = None,
    ) -> None:
        if not bucket:
            raise ValueError("bucket is required")
        if not 1 <= upload_ttl_seconds <= 3600:
            raise ValueError("upload_ttl_seconds must be between 1 and 3600")
        self.object_store = object_store
        self.job_queue = job_queue
        self.bucket = bucket
        self.upload_ttl_seconds = upload_ttl_seconds
        self.tenant_config = tenant_config
        self.repository = repository
        self.documents: dict[tuple[str, str], DocumentRecord] = {}
        self._idempotency: dict[str, str] = {}
        self._jobs: dict[str, IngestJob] = {}
        self._principal_groups: dict[tuple[str, str], frozenset[str]] = {}
        self._acl_versions: dict[str, int] = {}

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
        if self.repository is not None:
            await self.repository.create_document_version(
                tenant_id=tenant.tenant_id,
                doc_id=document_id,
                owner_id=tenant.subject,
                filename=filename,
                source_type=source_type.value,
                object_key=object_key,
                version_hash=request.checksum_sha256.lower(),
                size_bytes=request.size_bytes,
            )
        self.documents[(tenant.tenant_id, document_id)] = DocumentRecord(
            tenant_id=tenant.tenant_id,
            document_id=document_id,
            owner_id=tenant.subject,
            filename=filename,
            source_type=source_type,
            object_key=object_key,
            checksum_sha256=request.checksum_sha256.lower(),
            size_bytes=request.size_bytes,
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
        record = self.documents.get((tenant.tenant_id, document_id))
        if record is None and self.repository is not None:
            persisted = await self.repository.get_document(tenant.tenant_id, document_id)
            if persisted is not None:
                record = DocumentRecord(
                    tenant_id=tenant.tenant_id,
                    document_id=document_id,
                    owner_id=str(persisted["owner_id"]),
                    filename=str(persisted["filename"]),
                    source_type=SourceType(str(persisted["source_type"])),
                    object_key=str(persisted["object_key"]),
                    checksum_sha256=str(persisted["doc_version_hash"]),
                    size_bytes=int(persisted["size_bytes"]),
                    status=IngestStatus(str(persisted["status"])),
                    visibility=str(persisted["visibility"]),
                    allowed_users=tuple(persisted["allowed_users"]),
                    allowed_groups=tuple(persisted["allowed_groups"]),
                    classification=str(persisted["classification"]),
                )
                self.documents[(tenant.tenant_id, document_id)] = record
        if record is None:
            raise KeyError("document not found")
        if record.owner_id != tenant.subject:
            raise PermissionError("only the document owner can complete this upload")
        if record.event_id:
            return self._jobs[record.event_id]
        object_info = await self.object_store.head(record.object_key)
        if object_info.size_bytes != record.size_bytes:
            raise ValueError("uploaded object size does not match the declared size")
        if object_info.checksum_sha256 != record.checksum_sha256:
            raise ValueError("uploaded object checksum does not match the declared SHA-256")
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
            acl_version=self._acl_versions.get(tenant.tenant_id, 0),
            attempt=1,
        )
        await self.job_queue.publish(job)
        record.status = IngestStatus.QUEUED
        record.event_id = event_id
        self._idempotency[idempotency_key] = event_id
        self._jobs[event_id] = job
        return job

    def update_acl(
        self, document_id: str, update: AclUpdate, *, tenant: TenantContext
    ) -> int:
        record = self.documents.get((tenant.tenant_id, document_id))
        if record is None:
            raise KeyError("document not found")
        if record.owner_id != tenant.subject and "rag:admin" not in tenant.scopes:
            raise PermissionError("only the owner or tenant admin can update document ACL")
        record.visibility = update.visibility
        record.allowed_users = update.allowed_users
        record.allowed_groups = update.allowed_groups
        record.classification = update.classification
        next_version = self._acl_versions.get(tenant.tenant_id, 0) + 1
        self._acl_versions[tenant.tenant_id] = next_version
        return next_version

    def set_principal_groups(
        self, tenant_id: str, principal_id: str, groups: frozenset[str]
    ) -> None:
        self._principal_groups[(tenant_id, principal_id)] = groups
        self._acl_versions[tenant_id] = self._acl_versions.get(tenant_id, 0) + 1

    async def resolve_acl_async(self, tenant_id: str, principal_id: str) -> AclSnapshot:
        if self.repository is not None:
            return AclSnapshot(
                groups=self._principal_groups.get((tenant_id, principal_id), frozenset()),
                acl_version=await self.repository.get_acl_version(tenant_id),
            )
        return self.resolve_acl(tenant_id, principal_id)

    def resolve_acl(self, tenant_id: str, principal_id: str) -> AclSnapshot:
        return AclSnapshot(
            groups=self._principal_groups.get((tenant_id, principal_id), frozenset()),
            acl_version=self._acl_versions.get(tenant_id, 0),
        )

    async def can_access_async(
        self, tenant_id: str, principal_id: str, document_id: str,
        groups: tuple[str, ...] = (),
    ) -> bool:
        if self.repository is not None:
            effective_groups = groups or tuple(
                self._principal_groups.get((tenant_id, principal_id), frozenset())
            )
            return await self.repository.can_access(
                tenant_id, principal_id, document_id, effective_groups
            )
        return self.can_access(tenant_id, principal_id, document_id)

    def can_access(self, tenant_id: str, principal_id: str, document_id: str) -> bool:
        record = self.documents.get((tenant_id, document_id))
        if record is None or record.status in {
            IngestStatus.DELETING, IngestStatus.DELETED
        }:
            return False
        if record.visibility == "org_public" or record.owner_id == principal_id:
            return True
        if principal_id in record.allowed_users:
            return True
        groups = self._principal_groups.get((tenant_id, principal_id), frozenset())
        return record.visibility == "group" and bool(groups.intersection(record.allowed_groups))

    def get_ingest_context(self, tenant_id: str, document_id: str) -> DocumentIngestContext:
        """Compatibility helper for tests and local callers without tenant config."""
        return self._build_ingest_context(tenant_id, document_id, index_version="v1")

    async def resolve_ingest_context(
        self, tenant_id: str, document_id: str
    ) -> DocumentIngestContext:
        """Resolve trusted document metadata and the active index."""
        if self.repository is not None:
            return await self.repository.get_ingest_context(tenant_id, document_id)
        index_version = (
            await self.tenant_config.get_active_index(tenant_id)
            if self.tenant_config is not None
            else "v1"
        )
        return self._build_ingest_context(
            tenant_id, document_id, index_version=index_version
        )

    def _build_ingest_context(
        self, tenant_id: str, document_id: str, *, index_version: str
    ) -> DocumentIngestContext:
        record = self.documents.get((tenant_id, document_id))
        if record is None or record.status in {
            IngestStatus.DELETING, IngestStatus.DELETED
        }:
            raise KeyError("document not found")
        return DocumentIngestContext(
            tenant_id=record.tenant_id,
            doc_id=record.document_id,
            owner_id=record.owner_id,
            filename=record.filename,
            object_key=record.object_key,
            doc_version_hash=record.checksum_sha256,
            source_type=record.source_type.value,
            visibility=record.visibility,
            allowed_users=record.allowed_users,
            allowed_groups=record.allowed_groups,
            classification=record.classification,
            index_version=index_version,
        )

    async def get_status_async(self, document_id: str, *, tenant: TenantContext) -> IngestStatus:
        if self.repository is not None:
            allowed = await self.repository.can_access(
                tenant.tenant_id, tenant.subject, document_id, tuple(tenant.groups)
            )
            if not allowed:
                raise KeyError("document not found")
            return IngestStatus(await self.repository.get_status(tenant.tenant_id, document_id))
        return self.get_status(document_id, tenant=tenant)

    async def update_acl_async(
        self, document_id: str, update: AclUpdate, *, tenant: TenantContext
    ) -> tuple[int, int]:
        if self.repository is not None:
            return await self.repository.update_acl(
                tenant_id=tenant.tenant_id,
                doc_id=document_id,
                principal_id=tenant.subject,
                is_admin="rag:admin" in tenant.scopes,
                visibility=update.visibility,
                allowed_users=update.allowed_users,
                allowed_groups=update.allowed_groups,
                classification=update.classification,
            )
        version = self.update_acl(document_id, update, tenant=tenant)
        return version, version

    def get_status(self, document_id: str, *, tenant: TenantContext) -> IngestStatus:
        record = self.documents.get((tenant.tenant_id, document_id))
        if record is None or not self.can_access(
            tenant.tenant_id, tenant.subject, document_id
        ):
            raise KeyError("document not found")
        return record.status
