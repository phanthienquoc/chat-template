"""Document ingest context uses the tenant's active index."""

import asyncio

from rag_contracts.auth import TenantContext
from rag_contracts.events import SourceType
from rag_doc_service.service import DocumentRecord, DocumentService


class FakeObjectStore:
    async def create_upload_url(self, *args, **kwargs):
        return "https://objects.invalid/upload"

    async def head(self, key):
        raise AssertionError("head is not used by this test")

    async def get(self, key):
        raise AssertionError("get is not used by this test")

    async def delete(self, key):
        return None


class FakeQueue:
    async def publish(self, job):
        return None

    async def receive(self, *, max_messages=10):
        return []

    async def acknowledge(self, event_id):
        return None


class FakeTenantConfig:
    async def get_active_index(self, tenant_id: str) -> str:
        assert tenant_id == "tenant-a"
        return "v4"


def test_ingest_context_uses_tenant_active_index() -> None:
    async def scenario() -> None:
        service = DocumentService(
            object_store=FakeObjectStore(),
            job_queue=FakeQueue(),
            bucket="uploads",
            tenant_config=FakeTenantConfig(),
        )
        service.documents[("tenant-a", "doc-1")] = DocumentRecord(
            tenant_id="tenant-a",
            document_id="doc-1",
            owner_id="user-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key="tenant-a/doc-1/source.pdf",
            checksum_sha256="a" * 64,
            size_bytes=10,
        )
        context = await service.resolve_ingest_context("tenant-a", "doc-1")
        assert context.index_version == "v4"

    asyncio.run(scenario())


def test_ingest_context_uses_legacy_default_only_without_store() -> None:
    async def scenario() -> None:
        service = DocumentService(
            object_store=FakeObjectStore(),
            job_queue=FakeQueue(),
            bucket="uploads",
        )
        service.documents[("tenant-a", "doc-1")] = DocumentRecord(
            tenant_id="tenant-a",
            document_id="doc-1",
            owner_id="user-1",
            filename="source.pdf",
            source_type=SourceType.PDF,
            object_key="tenant-a/doc-1/source.pdf",
            checksum_sha256="a" * 64,
            size_bytes=10,
        )
        context = await service.get_ingest_context("tenant-a", "doc-1")
        assert context.index_version == "v1"

    asyncio.run(scenario())
