import hashlib

import pytest
from fastapi.testclient import TestClient

from rag_contracts.auth import TenantContext
from rag_contracts.models import AclUpdate, UploadRequest
from rag_core.testing.in_memory import InMemoryJobQueue, InMemoryObjectStore
from rag_doc_service.app import create_app
from rag_doc_service.service import DocumentService


def tenant(tenant_id="tenant-a", subject="user-a", scopes=frozenset({"rag:read", "rag:write"})):
    return TenantContext(
        issuer="https://issuer.example", subject=subject, tenant_id=tenant_id,
        audience="https://mcp.example", scopes=scopes,
    )


UPLOAD_BYTES = b"x" * 1024


def request(**overrides):
    values = {
        "filename": "report.pdf",
        "content_type": "application/pdf",
        "size_bytes": len(UPLOAD_BYTES),
        "checksum_sha256": hashlib.sha256(UPLOAD_BYTES).hexdigest(),
    }
    values.update(overrides)
    return UploadRequest(**values)


@pytest.fixture
def service():
    return DocumentService(
        object_store=InMemoryObjectStore(),
        job_queue=InMemoryJobQueue(),
        bucket="rag-local",
    )


@pytest.mark.asyncio
async def test_create_upload_scopes_object_key_to_verified_tenant(service):
    result = await service.create_upload(request(), tenant=tenant())
    assert result.object_key.startswith("tenant-a/")
    assert result.object_key.endswith("/report.pdf")
    assert result.required_headers["Content-Length"] == "1024"
    assert result.required_headers["Content-Type"] == "application/pdf"
    assert result.required_headers["x-amz-checksum-sha256"]


@pytest.mark.asyncio
async def test_upload_rejects_path_traversal(service):
    with pytest.raises(ValueError):
        await service.create_upload(request(filename="../../secret.pdf"), tenant=tenant())


@pytest.mark.asyncio
async def test_complete_upload_emits_idempotent_ingest_job(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    service.object_store.objects[uploaded.object_key] = UPLOAD_BYTES
    first = await service.complete_upload(uploaded.document_id, tenant=tenant())
    second = await service.complete_upload(uploaded.document_id, tenant=tenant())
    assert first.event_id == second.event_id
    assert first.idempotency_key == second.idempotency_key
    assert first.s3_uri.startswith("s3://rag-local/tenant-a/")


@pytest.mark.asyncio
async def test_document_is_not_visible_across_tenants(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    with pytest.raises(KeyError):
        service.get_status(uploaded.document_id, tenant=tenant("tenant-b"))


@pytest.mark.asyncio
async def test_only_owner_can_complete_upload(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    with pytest.raises(PermissionError):
        await service.complete_upload(
            uploaded.document_id, tenant=tenant(subject="other-user")
        )


def test_upload_endpoint_enforces_scope(service):
    app = create_app(service, lambda: tenant(scopes=frozenset({"rag:read"})))
    response = TestClient(app).post(
        "/v1/documents/uploads",
        json={
            "filename": "report.pdf", "content_type": "application/pdf",
            "size_bytes": 1024, "checksum_sha256": "a" * 64,
        },
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_acl_update_increments_version_and_resolves_group_access(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    version = service.update_acl(
        uploaded.document_id,
        AclUpdate(visibility="group", allowed_groups=("finance",)),
        tenant=tenant(),
    )
    service.set_principal_groups("tenant-a", "user-b", frozenset({"finance"}))
    snapshot = service.resolve_acl("tenant-a", "user-b")
    assert version == 1
    assert snapshot.acl_version == 2
    assert service.can_access("tenant-a", "user-b", uploaded.document_id)


@pytest.mark.asyncio
async def test_acl_update_rejects_non_owner_and_non_admin(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    with pytest.raises(PermissionError):
        service.update_acl(
            uploaded.document_id,
            AclUpdate(visibility="org_public"),
            tenant=tenant(subject="user-b"),
        )


@pytest.mark.asyncio
async def test_ingest_context_contains_server_owned_acl_metadata(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    context = service.get_ingest_context("tenant-a", uploaded.document_id)
    assert context.owner_id == "user-a"
    assert context.tenant_id == "tenant-a"
    assert context.visibility == "private"
    assert context.doc_version_hash == hashlib.sha256(UPLOAD_BYTES).hexdigest()


def test_internal_acl_endpoint_requires_service_token(service):
    uploaded = service.documents
    app = create_app(service, lambda: tenant(), service_token="worker-secret")
    client = TestClient(app)
    denied = client.get(
        "/internal/v1/tenants/tenant-a/principals/user-a/acl"
    )
    assert denied.status_code == 401
    allowed = client.get(
        "/internal/v1/tenants/tenant-a/principals/user-a/acl",
        headers={"Authorization": "Bearer worker-secret"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["acl_version"] == 0


@pytest.mark.asyncio
async def test_complete_upload_rejects_wrong_object_size(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    service.object_store.objects[uploaded.object_key] = b"wrong-size"
    with pytest.raises(ValueError, match="size"):
        await service.complete_upload(uploaded.document_id, tenant=tenant())


@pytest.mark.asyncio
async def test_complete_upload_rejects_wrong_checksum(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    service.object_store.objects[uploaded.object_key] = b"z" * len(UPLOAD_BYTES)
    with pytest.raises(ValueError, match="checksum"):
        await service.complete_upload(uploaded.document_id, tenant=tenant())


@pytest.mark.asyncio
async def test_private_document_status_is_not_visible_to_other_tenant_users(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
    with pytest.raises(KeyError):
        service.get_status(uploaded.document_id, tenant=tenant(subject="user-b"))
