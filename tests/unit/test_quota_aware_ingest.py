from io import BytesIO

import pytest
from pypdf import PdfWriter

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.models import DocumentIngestContext
from rag_contracts.ports.interfaces import Embedding, OcrPage
from rag_core.chunking.pdf import PdfBlock
from rag_core.quotas import QuotaUsage, TenantQuotaExceeded, TenantQuotaManager
from rag_core.testing.in_memory import InMemoryObjectStore, InMemoryVectorStore
from rag_ingest_worker.quota_processor import QuotaAwareRagIngestProcessor


class FakeQuotaStore:
    def __init__(self):
        self.counters = {}
        self.idempotency = {}

    async def consume(self, key, amount, *, limit, ttl_seconds, idempotency_key=None):
        if idempotency_key and idempotency_key in self.idempotency:
            return QuotaUsage(
                self.counters.get(key, 0), True, ttl_seconds, already_consumed=True
            )
        used = self.counters.get(key, 0)
        if used + amount > limit:
            return QuotaUsage(used, False, ttl_seconds)
        self.counters[key] = used + amount
        if idempotency_key:
            self.idempotency[idempotency_key] = amount
        return QuotaUsage(self.counters[key], True, ttl_seconds)

    async def release(self, key, idempotency_key):
        amount = self.idempotency.pop(idempotency_key, 0)
        self.counters[key] = max(0, self.counters.get(key, 0) - amount)



def pdf_bytes(page_count=2):
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=72, height=72)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class StubEmbeddings:
    async def embed(self, texts, *, input_type="query"):
        return [Embedding(values=(0.1, 0.2)) for _ in texts]


class StubOcr:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.calls = 0

    async def extract(self, content, *, content_type):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Textract unavailable")
        return [OcrPage(page_number=1, markdown=" ".join(["extracted"] * 500))]


def make_job():
    return IngestJob(
        event_id="evt-1",
        idempotency_key="tenant-a:doc-a:0123456789abcdef:v1",
        tenant_id="tenant-a",
        doc_id="doc-a",
        source_type=SourceType.PDF,
        s3_uri="s3://rag-bucket/tenant-a/doc-a/source",
        schema_version="v1",
        acl_version=2,
    )


def make_context():
    return DocumentIngestContext(
        tenant_id="tenant-a",
        doc_id="doc-a",
        owner_id="user-a",
        filename="scan.pdf",
        object_key="tenant-a/doc-a/source",
        doc_version_hash="0123456789abcdef",
        source_type="pdf",
        visibility="private",
        allowed_groups=(),
        index_version="v1",
    )


def make_processor(quota_manager, ocr):
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = pdf_bytes(2)
    return QuotaAwareRagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=InMemoryVectorStore(),
        bucket="rag-bucket",
        ocr=ocr,
        quota_manager=quota_manager,
        pdf_extractor=lambda _: [
            PdfBlock(page_number=1, text=""),
            PdfBlock(page_number=2, text=""),
        ],
    )


@pytest.mark.asyncio
async def test_ingest_processor_reserves_full_pdf_pages_before_ocr():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, ocr_pages_monthly_limit=10)
    ocr = StubOcr()
    processor = make_processor(manager, ocr)
    result = await processor.process(make_job(), context=make_context())
    assert result.chunk_ids
    assert ocr.calls == 1
    assert sum(store.counters.values()) == 2


@pytest.mark.asyncio
async def test_ingest_processor_releases_ocr_reservation_when_textract_fails():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, ocr_pages_monthly_limit=10)
    processor = make_processor(manager, StubOcr(fail=True))
    with pytest.raises(RuntimeError, match="Textract unavailable"):
        await processor.process(make_job(), context=make_context())
    assert sum(store.counters.values()) == 0
    assert store.idempotency == {}


@pytest.mark.asyncio
async def test_ingest_processor_blocks_ocr_when_monthly_page_limit_is_exceeded():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, ocr_pages_monthly_limit=1)
    ocr = StubOcr()
    processor = make_processor(manager, ocr)
    with pytest.raises(TenantQuotaExceeded, match="ocr_pages_per_month"):
        await processor.process(make_job(), context=make_context())
    assert ocr.calls == 0


@pytest.mark.asyncio
async def test_retry_does_not_refund_a_previously_reserved_ocr_job():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, ocr_pages_monthly_limit=10)
    job = make_job()
    reservation = await manager.reserve_ocr_pages(
        job.tenant_id, 2, idempotency_key=job.idempotency_key
    )
    assert reservation.already_consumed is False
    processor = make_processor(manager, StubOcr(fail=True))
    with pytest.raises(RuntimeError, match="Textract unavailable"):
        await processor.process(job, context=make_context())
    assert sum(store.counters.values()) == 2
