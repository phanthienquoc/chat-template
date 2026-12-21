import pytest

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.models import DocumentIngestContext
from rag_contracts.ports.interfaces import Embedding, OcrPage
from rag_core.chunking.csv import CsvColumn, CsvSchema
from rag_core.chunking.pdf import PdfBlock, PdfChunker
from rag_core.testing.in_memory import InMemoryObjectStore, InMemoryVectorStore
from rag_ingest_worker.processor import RagIngestProcessor


class StubEmbeddings:
    async def embed(self, texts, *, input_type="query"):
        assert input_type == "passage"
        return [Embedding(values=(0.1, 0.2)) for _ in texts]


class StubOcr:
    async def extract(self, content, *, content_type):
        return [OcrPage(page_number=1, markdown="OCR extracted text")]


class StubCsvDatasetLoader:
    def __init__(self):
        self.calls = []

    async def load(self, content, schema, **kwargs):
        self.calls.append((content, schema, kwargs))


def make_job(source_type=SourceType.PDF, tenant_id="tenant-a"):
    return IngestJob(
        event_id="evt-1",
        idempotency_key=f"{tenant_id}:doc-a:0123456789abcdef:v1",
        tenant_id=tenant_id,
        doc_id="doc-a",
        source_type=source_type,
        s3_uri="s3://rag-bucket/tenant-a/doc-a/source",
        schema_version="v1",
        acl_version=2,
    )


def context(schema=None, tenant_id="tenant-a"):
    return DocumentIngestContext(
        tenant_id=tenant_id,
        doc_id="doc-a",
        owner_id="user-a",
        filename="source.pdf" if schema is None else "sales.csv",
        object_key="tenant-a/doc-a/source",
        doc_version_hash="0123456789abcdef",
        source_type="pdf" if schema is None else "csv",
        visibility="private",
        allowed_groups=("finance",),
        index_version="v1",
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
        chunk_manifest_writer=StubChunkManifestWriter(),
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
    stored_record = vectors.records["tenant-a"][result.chunk_ids[0]]
    assert stored_record.sparse_indices
    assert len(stored_record.sparse_indices) == len(stored_record.sparse_values)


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
        chunk_manifest_writer=StubChunkManifestWriter(),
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
    dataset_loader = StubCsvDatasetLoader()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        chunk_manifest_writer=StubChunkManifestWriter(),
        csv_schemas={"sales": schema},
        csv_dataset_loader=dataset_loader,
    )

    result = await processor.process(
        make_job(SourceType.CSV), context=context(schema)
    )
    stored = await vectors.query("tenant-a", (0.1, 0.2), top_k=1)
    metadata = stored[0]["metadata"]
    assert len(result.chunk_ids) == 1
    assert metadata["row_id"] == "order-1"
    assert metadata["dataset"] == "sales"
    assert "secret@example.com" not in metadata["content"]
    assert len(dataset_loader.calls) == 1
    loaded_content, loaded_schema, loader_context = dataset_loader.calls[0]
    assert loaded_content.startswith(b"order_id")
    assert loaded_schema is schema
    assert loader_context["tenant_id"] == "tenant-a"
    assert loader_context["dataset_id"] == "doc-a"
    assert loader_context["schema_version"] == "v1"


@pytest.mark.asyncio
async def test_csv_ingest_requires_schema():
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"order_id\n1\n"
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=InMemoryVectorStore(),
        bucket="rag-bucket",
        chunk_manifest_writer=StubChunkManifestWriter(),
    )
    schema = CsvSchema(
        dataset_name="sales",
        primary_key="order_id",
        columns={"order_id": CsvColumn(required=True)},
    )
    with pytest.raises(ValueError, match="configured CsvSchema"):
        await processor.process(make_job(SourceType.CSV), context=context(schema))


@pytest.mark.asyncio
async def test_processor_rejects_context_for_another_tenant():
    processor = RagIngestProcessor(
        object_store=InMemoryObjectStore(),
        embeddings=StubEmbeddings(),
        vector_store=InMemoryVectorStore(),
        bucket="rag-bucket",
    )
    with pytest.raises(ValueError, match="different"):
        await processor.process(make_job(), context=context(tenant_id="tenant-b"))


@pytest.mark.asyncio
async def test_processor_rejects_wrong_s3_bucket():
    processor = RagIngestProcessor(
        object_store=InMemoryObjectStore(),
        embeddings=StubEmbeddings(),
        vector_store=InMemoryVectorStore(),
        bucket="another-bucket",
    )
    with pytest.raises(ValueError, match="configured upload bucket"):
        await processor.process(make_job(), context=context())


@pytest.mark.asyncio
async def test_pdf_ocr_fills_only_pages_without_text_layer():
    class PartialOcr:
        async def extract(self, content, *, content_type):
            return [OcrPage(page_number=2, markdown="Scanned page content")]

    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"mixed-pdf"
    vectors = InMemoryVectorStore()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        chunk_manifest_writer=StubChunkManifestWriter(),
        ocr=PartialOcr(),
        pdf_extractor=lambda _: [
            PdfBlock(page_number=1, text="Text layer content"),
            PdfBlock(page_number=2, text=""),
        ],
        pdf_chunker=PdfChunker(min_tokens=1, max_tokens=20, overlap_ratio=0),
    )
    await processor.process(make_job(), context=context())
    stored = await vectors.query("tenant-a", (0.1, 0.2), top_k=5)
    assert {item["metadata"]["page"] for item in stored} == {1, 2}



@pytest.mark.asyncio
async def test_ingest_fails_closed_when_manifest_writer_is_missing():
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"pdf-bytes"
    vectors = InMemoryVectorStore()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        pdf_extractor=lambda _: [
            PdfBlock(page_number=1, section_title="Policy", text="Refunds within 30 days.")
        ],
        pdf_chunker=PdfChunker(min_tokens=1, max_tokens=20, overlap_ratio=0),
    )

    with pytest.raises(RuntimeError, match="chunk manifest writer is required"):
        await processor.process(make_job(), context=context())

    assert vectors.records.get("tenant-a", {}) == {}


class StubChunkManifestWriter:
    def __init__(self):
        self.calls = []

    async def persist(self, **kwargs):
        self.calls.append(kwargs)


@pytest.mark.asyncio
async def test_ingest_persists_manifest_after_vector_upsert():
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"pdf-bytes"
    vectors = InMemoryVectorStore()
    manifest = StubChunkManifestWriter()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        chunk_manifest_writer=manifest,
        pdf_extractor=lambda _: [
            PdfBlock(page_number=1, section_title="Policy", text="Refunds within 30 days.")
        ],
        pdf_chunker=PdfChunker(min_tokens=1, max_tokens=20, overlap_ratio=0),
    )
    result = await processor.process(make_job(), context=context())
    assert manifest.calls == [
        {
            "tenant_id": "tenant-a",
            "doc_id": "doc-a",
            "doc_version_hash": "0123456789abcdef",
            "index_version": "v1",
            "chunk_ids": result.chunk_ids,
        }
    ]
    assert all(chunk_id in vectors.records["tenant-a"] for chunk_id in result.chunk_ids)


@pytest.mark.asyncio
async def test_ingest_propagates_manifest_failure_for_safe_retry():
    class FailingManifestWriter:
        async def persist(self, **kwargs):
            raise RuntimeError("database unavailable")
    objects = InMemoryObjectStore()
    objects.objects["tenant-a/doc-a/source"] = b"pdf-bytes"
    vectors = InMemoryVectorStore()
    processor = RagIngestProcessor(
        object_store=objects,
        embeddings=StubEmbeddings(),
        vector_store=vectors,
        bucket="rag-bucket",
        chunk_manifest_writer=FailingManifestWriter(),
        pdf_extractor=lambda _: [
            PdfBlock(page_number=1, section_title="Policy", text="Refunds within 30 days.")
        ],
        pdf_chunker=PdfChunker(min_tokens=1, max_tokens=20, overlap_ratio=0),
    )
    with pytest.raises(RuntimeError, match="database unavailable"):
        await processor.process(make_job(), context=context())
    assert len(vectors.records["tenant-a"]) == 1
