import pytest

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.models import DocumentIngestContext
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
        tenant_id="tenant-a",
        doc_id="doc-a",
        owner_id="user-a",
        filename="source.pdf" if schema is None else "sales.csv",
        object_key="tenant-a/doc-a/source",
        doc_version_hash="0123456789abcdef",
        source_type="pdf" if schema is None else "csv",
        visibility="private",
        allowed_groups=("finance",),
        index_version="v1",
        csv_schema=schema,
    )
