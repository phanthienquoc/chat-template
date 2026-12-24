from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from rag_contracts.auth import TenantContext
from rag_contracts.events import IngestJob, IngestStatus, SourceType
from rag_contracts.models import AclUpdate, DocumentIngestContext, UploadRequest
from rag_contracts.ports.document_repository import (
    DocumentSnapshot,
    DocumentVersionUnavailable,
)
from rag_contracts.ports.interfaces import ObjectInfo
from rag_doc_service.app import create_app
from rag_doc_service.service import DocumentService


class StubObjectStore:
    def __init__(self) -> None:
        self.info = ObjectInfo(size_bytes=32, checksum_sha256="a" * 64)

    async def create_upload_url(self, key, **kwargs):
        return "https://uploads.example.test/signed"

    async def head(self, key):
        return self.info


def tenant() -> TenantContext:
    return TenantContext(
        issuer="https://issuer.example.test",
        subject="owner-1",
        tenant_id="tenant-a",
        audience="doc-service",
        scopes=frozenset({"rag:write", "rag:read"}),
    )


def service_for(repository):
    return DocumentService(
        object_store=StubObjectStore(),
        job_queue=AsyncMock(),
        repository=repository,
        bucket="rag-bucket",
    )


@pytest.mark.asyncio
async def test_create_upload_persists_document_before_returning_signed_url():
    repository = AsyncMock()
    repository.create_document.return_value = DocumentSnapshot(
        tenant_id="tenant-a",
        doc_id="doc-1",
        owner_id="owner-1",
        filename="policy.pdf",
        source_type=SourceType.PDF,
        object_key="tenant-a/doc-1/policy.pdf",
        checksum_sha256="a" * 64,
        size_bytes=32,
        status=IngestStatus.UPLOADED,
        event_id=None,
        visibility="private",
        allowed_users=(),
        allowed_groups=(),
        classification="internal",
        acl_revision=0,
        doc_version_hash="a" * 64,
    )
    service = service_for(repository)

    result = await service.create_upload(
        UploadRequest(
            filename="policy.pdf",
            content_type="application/pdf",
            size_bytes=32,
            checksum_sha256="a" * 64,
        ),
        tenant=tenant(),
    )

    repository.create_document.assert_awaited_once()
    document = repository.create_document.await_args.args[0]
    assert document.tenant_id == "tenant-a"
    assert document.owner_id == "owner-1"
    assert result.document_id.startswith("doc_")


@pytest.mark.asyncio
async def test_complete_upload_verifies_object_before_committing_job():
    repository = AsyncMock()
    repository.get_document.return_value = DocumentSnapshot(
        tenant_id="tenant-a",
        doc_id="doc-1",
        owner_id="owner-1",
        filename="policy.pdf",
        source_type=SourceType.PDF,
        object_key="tenant-a/doc-1/policy.pdf",
        checksum_sha256="a" * 64,
        size_bytes=32,
        status=IngestStatus.UPLOADED,
        event_id=None,
        visibility="private",
        allowed_users=(),
        allowed_groups=(),
        classification="internal",
        acl_revision=0,
        doc_version_hash="a" * 64,
    )
    repository.get_active_index.return_value = "v1"
    job = IngestJob(
        event_id="evt-1",
        idempotency_key="tenant-a:doc-1",
        tenant_id="tenant-a",
        doc_id="doc-1",
        source_type=SourceType.PDF,
        s3_uri="s3://rag-bucket/tenant-a/doc-1/policy.pdf",
        schema_version="v1",
        acl_version=0,
        attempt=1,
    )
    repository.complete_upload.return_value = job
    repository.claim_outbox.return_value = []
    queue = AsyncMock()
    service = DocumentService(
        object_store=StubObjectStore(),
        job_queue=queue,
        repository=repository,
        bucket="rag-bucket",
    )

    result = await service.complete_upload("doc-1", tenant=tenant())

    assert result.event_id == "evt-1"
    repository.complete_upload.assert_awaited_once()
    repository.claim_outbox.assert_awaited_once_with(
        tenant_id="tenant-a",
        event_type="document.ingest.requested",
        worker_id=service._outbox_worker_id,
        limit=100,
        lease_seconds=60,
    )
    queue.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_complete_upload_fails_closed_on_checksum_mismatch():
    repository = AsyncMock()
    repository.get_document.return_value = DocumentSnapshot(
        tenant_id="tenant-a",
        doc_id="doc-1",
        owner_id="owner-1",
        filename="policy.pdf",
        source_type=SourceType.PDF,
        object_key="tenant-a/doc-1/policy.pdf",
        checksum_sha256="a" * 64,
        size_bytes=32,
        status=IngestStatus.UPLOADED,
        event_id=None,
        visibility="private",
        allowed_users=(),
        allowed_groups=(),
        classification="internal",
        acl_revision=0,
        doc_version_hash="a" * 64,
    )
    object_store = StubObjectStore()
    object_store.info = ObjectInfo(size_bytes=32, checksum_sha256="b" * 64)
    service = DocumentService(
        object_store=object_store,
        job_queue=AsyncMock(),
        repository=repository,
        bucket="rag-bucket",
    )

    with pytest.raises(ValueError, match="checksum"):
        await service.complete_upload("doc-1", tenant=tenant())
    repository.complete_upload.assert_not_awaited()


@pytest.mark.asyncio
async def test_principal_group_sync_uses_durable_repository_and_returns_tenant_epoch():
    repository = AsyncMock()
    repository.set_principal_groups.return_value = 12
    service = service_for(repository)

    version = await service.set_principal_groups(
        "tenant-a", "principal-1", ("finance", "ops")
    )

    assert version == 12
    repository.set_principal_groups.assert_awaited_once_with(
        tenant_id="tenant-a", principal_id="principal-1", groups=("finance", "ops")
    )


@pytest.mark.asyncio
async def test_acl_and_access_methods_delegate_to_durable_repository():
    repository = AsyncMock()
    repository.update_acl.return_value = (4, 12)
    repository.resolve_acl.return_value = (frozenset({"finance"}), 12)
    repository.can_access.return_value = True
    service = service_for(repository)

    revision = await service.update_acl(
        "doc-1", AclUpdate(visibility="group", allowed_groups=("finance",)), tenant=tenant()
    )
    acl = await service.resolve_acl("tenant-a", "owner-1")
    allowed = await service.can_access("tenant-a", "owner-1", "doc-1")

    assert revision == (4, 12)
    assert acl.groups == frozenset({"finance"})
    assert acl.acl_version == 12
    assert allowed is True
    repository.update_acl.assert_awaited_once()
    repository.resolve_acl.assert_awaited_once_with("tenant-a", "owner-1")
    repository.can_access.assert_awaited_once_with("tenant-a", "owner-1", "doc-1")


@pytest.mark.asyncio
async def test_status_requires_fresh_authoritative_access_check():
    repository = AsyncMock()
    repository.can_access.return_value = True
    repository.get_status.return_value = IngestStatus.INDEXED
    service = service_for(repository)

    result = await service.get_status("doc-1", tenant=tenant())

    assert result is IngestStatus.INDEXED
    repository.can_access.assert_awaited_once_with("tenant-a", "owner-1", "doc-1")
    repository.get_status.assert_awaited_once_with("tenant-a", "doc-1")


@pytest.mark.asyncio
async def test_ingest_context_is_loaded_from_repository():
    repository = AsyncMock()
    expected = DocumentIngestContext(
        tenant_id="tenant-a",
        doc_id="doc-1",
        owner_id="owner-1",
        filename="policy.pdf",
        object_key="tenant-a/doc-1/policy.pdf",
        doc_version_hash="a" * 64,
        source_type="pdf",
        visibility="private",
        index_version="v1",
    )
    repository.get_ingest_context.return_value = expected
    service = service_for(repository)

    result = await service.get_ingest_context("tenant-a", "doc-1")

    assert result is expected
    repository.get_ingest_context.assert_awaited_once_with("tenant-a", "doc-1")


def test_unresolved_current_version_is_sanitized_as_service_unavailable():
    repository = AsyncMock()
    repository.get_ingest_context.side_effect = DocumentVersionUnavailable(
        "internal database detail must not escape"
    )
    app = create_app(
        service_for(repository),
        lambda: tenant(),
        service_token="internal-test-token",
    )

    response = TestClient(app).get(
        "/internal/v1/tenants/tenant-a/documents/doc-1/ingest-context",
        headers={"Authorization": "Bearer internal-test-token"},
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Document version is temporarily unavailable"}
    assert "internal database detail" not in response.text
