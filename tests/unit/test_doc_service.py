import pytest
from fastapi.testclient import TestClient

from rag_contracts.auth import TenantContext
from rag_contracts.models import UploadRequest
from rag_core.testing.in_memory import InMemoryJobQueue, InMemoryObjectStore
from rag_doc_service.app import create_app
from rag_doc_service.service import DocumentService


def tenant(tenant_id="tenant-a", subject="user-a", scopes=frozenset({"rag:read", "rag:write"})):
    return TenantContext(
        issuer="https://issuer.example", subject=subject, tenant_id=tenant_id,
        audience="https://mcp.example", scopes=scopes,
    )


def request(**overrides):
    values = {
        "filename": "report.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1024,
        "checksum_sha256": "a" * 64,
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


@pytest.mark.asyncio
async def test_upload_rejects_path_traversal(service):
    with pytest.raises(ValueError):
        await service.create_upload(request(filename="../../secret.pdf"), tenant=tenant())


@pytest.mark.asyncio
async def test_complete_upload_emits_idempotent_ingest_job(service):
    uploaded = await service.create_upload(request(), tenant=tenant())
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
