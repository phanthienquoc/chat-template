import pytest

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.ports.interfaces import Embedding, OcrPage
from rag_core.chunking.csv import CsvColumn, CsvSchema
from rag_core.chunking.pdf import PdfBlock, PdfChunker
from rag_core.testing.in_memory import InMemoryObjectStore, InMemoryVectorStore
from rag_ingest_worker.processor import DocumentIngestContext, RagIngestProcessor


class StubEmbeddings:
    async def embed(self, texts, *, input_type="query"):
        assert input_type == "passage"
        return [Embedding(values=(0.1, 0.2)) for _ in texts]


class StubOcr:
    async def extract(self, content, *, content_type):
        return [OcrPage(page_number=1, markdown="OCR extracted text")]


def make_job(source_type=SourceType.PDF):
    return IngestJob(
        event_id="evt-1",
        idempotency_key="tenant-a:doc-a:0123456789abcdef:v1",
        tenant_id="tenant-a",
        doc_id="doc-a",
        source_type=source_type,
        s3_uri="s3://rag-bucket/tenant-a/doc-a/source",
        schema_version="v1",
        acl_version=2,
    )


def context(schema=None):
    return DocumentIngestContext(
        filename="source.pdf" if schema is None else "sales.csv",
        owner_id="user-a",
        visibility="private",
        allowed_groups=("finance",),
        index_version="v1",
        csv_schema=schema,
    )


@pytest.mark.asyncio
async def test_pdf_ingest_extracts_chunks_embeds_and_upserts():
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"pdf-bytes"
    vectors = InMemoryVectorStore()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        pdf_extractor=lambda _: [
            PdfBlock(page_number=3, section_title="Policy", text="Refunds within 30 days.")
        ],
        pdf_chunker=PdfChunker(min_tokens=1, max_tokens=20, overlap_ratio=0),
    )

    result = await processor.process(make_job(), context=context())

    assert len(result.chunk_ids) == 1
    stored = await vectors.query("tenant-a", (0.1, 0.2), top_k=1)
    assert stored[0]["metadata"]["page"] == 3
    assert stored[0]["metadata"]["allowed_groups"] == ["finance"]


@pytest.mark.asyncio
async def test_pdf_uses_ocr_when_text_layer_is_empty():
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"scanned-pdf"
    vectors = InMemoryVectorStore()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        ocr=StubOcr(),
        pdf_extractor=lambda _: [],
        pdf_chunker=PdfChunker(min_tokens=1, max_tokens=20, overlap_ratio=0),
    )

    result = await processor.process(make_job(), context=context())
    assert len(result.chunk_ids) == 1


@pytest.mark.asyncio
async def test_csv_ingest_excludes_pii_and_keeps_row_citations():
    schema = CsvSchema(
        dataset_name="sales",
        primary_key="order_id",
        columns={
            "order_id": CsvColumn(required=True),
            "amount": CsvColumn(data_type="number", required=True),
            "email": CsvColumn(pii=True),
        },
    )
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = (
        b"order_id,amount,email\norder-1,100,secret@example.com\n"
    )
    vectors = InMemoryVectorStore()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
    )

    result = await processor.process(make_job(SourceType.CSV), context=context(schema))
    stored = await vectors.query("tenant-a", (0.1, 0.2), top_k=1)
    metadata = stored[0]["metadata"]
    assert len(result.chunk_ids) == 1
    assert metadata["row_id"] == "order-1"
    assert metadata["dataset"] == "sales"
    assert "secret@example.com" not in metadata["content"]


@pytest.mark.asyncio
async def test_csv_ingest_requires_schema():
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"order_id\n1\n"
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=InMemoryVectorStore(),
        bucket="rag-bucket",
    )
    with pytest.raises(ValueError, match="CsvSchema"):
        await processor.process(make_job(SourceType.CSV), context=context())
