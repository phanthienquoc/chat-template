import httpx
import pytest

from rag_ingest_worker.doc_service_client import DocServiceContextResolver


@pytest.mark.asyncio
async def test_worker_resolves_server_owned_ingest_context():
    def handler(request):
        assert request.headers["Authorization"] == "Bearer internal-secret"
        return httpx.Response(
            200,
            json={
                "tenant_id": "tenant-a",
                "doc_id": "doc-a",
                "owner_id": "user-a",
                "filename": "report.pdf",
                "object_key": "tenant-a/doc-a/report.pdf",
                "doc_version_hash": "abc123",
                "source_type": "pdf",
                "visibility": "private",
                "allowed_users": [],
                "allowed_groups": ["finance"],
                "classification": "internal",
                "index_version": "v1",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceContextResolver(
            base_url="https://docs.example",
            service_token="internal-secret",
            client=client,
        )
        context = await resolver.resolve("tenant-a", "doc-a")
    assert context.owner_id == "user-a"
    assert context.allowed_groups == ("finance",)


@pytest.mark.asyncio
async def test_worker_rejects_context_for_another_tenant():
    async def handler(request):
        return httpx.Response(
            200,
            json={
                "tenant_id": "tenant-b",
                "doc_id": "doc-a",
                "owner_id": "user-a",
                "filename": "report.pdf",
                "object_key": "tenant-b/doc-a/report.pdf",
                "doc_version_hash": "abc123",
                "source_type": "pdf",
                "visibility": "private",
                "index_version": "v1",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resolver = DocServiceContextResolver(
            base_url="https://docs.example",
            service_token="token",
            client=client,
        )
        with pytest.raises(ValueError, match="different tenant"):
            await resolver.resolve("tenant-a", "doc-a")
