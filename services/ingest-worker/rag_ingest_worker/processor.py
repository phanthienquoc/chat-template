"""PDF and CSV ingestion pipeline from object storage to vector index."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import urlparse

from rag_contracts.events import IngestJob, SourceType
from rag_contracts.models import DocumentIngestContext
from rag_contracts.ports.interfaces import EmbeddingProvider, ObjectStore, OcrProvider, VectorStore
from rag_contracts.vector_record import VectorMetadata, VectorRecord
from rag_core.chunking.csv import CsvSchema, serialize_csv
from rag_core.chunking.pdf import (
    PdfBlock,
    PdfChunker,
    blocks_from_markdown,
    extract_pdf_blocks,
)
from rag_core.retrieval.sparse import HashingSparseEncoder


@dataclass(frozen=True, slots=True)
class IngestResult:
    tenant_id: str
    doc_id: str
    index_version: str
    chunk_ids: tuple[str, ...]


class DocumentContextResolver(Protocol):
    async def resolve(self, tenant_id: str, doc_id: str) -> DocumentIngestContext: ...


class ChunkManifestWriter(Protocol):
    async def persist(
        self,
        *,
        tenant_id: str,
        doc_id: str,
        doc_version_hash: str,
        index_version: str,
        chunk_ids: tuple[str, ...],
    ) -> None: ...


class CsvDatasetWriter(Protocol):
    async def load(
        self,
        content: bytes | str,
        schema: CsvSchema,
        *,
        tenant_id: str,
        dataset_id: str,
        doc_id: str,
        owner_id: str,
        visibility: str,
        allowed_users: tuple[str, ...] = (),
        allowed_groups: tuple[str, ...] = (),
        schema_version: str,
    ) -> object: ...


class RagIngestProcessor:
    def __init__(
        self,
        *,
        object_store: ObjectStore,
        embeddings: EmbeddingProvider,
        vector_store: VectorStore,
        bucket: str,
        context_resolver: DocumentContextResolver | None = None,
        csv_schemas: dict[str, CsvSchema] | None = None,
        csv_dataset_loader: CsvDatasetWriter | None = None,
        chunk_manifest_writer: ChunkManifestWriter | None = None,
        sparse_encoder: HashingSparseEncoder | None = None,
        ocr: OcrProvider | None = None,
        pdf_chunker: PdfChunker | None = None,
        pdf_extractor: Callable[[bytes], list[PdfBlock]] = extract_pdf_blocks,
        embedding_batch_size: int = 64,
    ) -> None:
        if not 1 <= embedding_batch_size <= 256:
            raise ValueError("embedding_batch_size must be between 1 and 256")
        if not bucket:
            raise ValueError("bucket is required")
        self.object_store = object_store
        self.embeddings = embeddings
        self.vector_store = vector_store
        self.bucket = bucket
        self.context_resolver = context_resolver
        self.csv_schemas = csv_schemas or {}
        self.csv_dataset_loader = csv_dataset_loader
        self.chunk_manifest_writer = chunk_manifest_writer
        self.sparse_encoder = sparse_encoder or HashingSparseEncoder()
        self.ocr = ocr
        self.pdf_chunker = pdf_chunker or PdfChunker()
        self.pdf_extractor = pdf_extractor
        self.embedding_batch_size = embedding_batch_size

    async def process(
        self,
        job: IngestJob,
        *,
        context: DocumentIngestContext | None = None,
    ) -> IngestResult:
        if context is None:
            if self.context_resolver is None:
                raise ValueError("a trusted document context resolver is required")
            context = await self.context_resolver.resolve(job.tenant_id, job.doc_id)
        if context.tenant_id != job.tenant_id or context.doc_id != job.doc_id:
            raise ValueError("resolved document context does not match the ingestion event")
        if context.source_type != job.source_type.value:
            raise ValueError("resolved document source type does not match the ingestion event")
        if not context.owner_id or not context.filename or not context.index_version:
            raise ValueError("owner_id, filename and index_version are required")

        parsed = urlparse(job.s3_uri)
        if parsed.scheme != "s3" or parsed.netloc != self.bucket or not parsed.path:
            raise ValueError("IngestJob S3 URI does not match the configured upload bucket")
        object_key = parsed.path.lstrip("/")
        if object_key != context.object_key:
            raise ValueError("IngestJob object key does not match the trusted document record")
        version_hash = job.idempotency_key.split(":")[-2]
        if version_hash != context.doc_version_hash:
            raise ValueError("IngestJob version hash does not match the trusted document record")
        if not self.chunk_manifest_writer:
            raise RuntimeError("chunk manifest writer is required before ingestion can proceed")
        content = await self.object_store.get(object_key)

        rows: list[tuple[int, int, str | None, str | None, str]]
        if job.source_type is SourceType.PDF:
            blocks = self.pdf_extractor(content)
            if not blocks:
                if self.ocr is None:
                    raise ValueError("PDF has no text layer and no OCR provider is configured")
                pages = await self.ocr.extract(content, content_type="application/pdf")
                blocks = [
                    block
                    for page in pages
                    for block in blocks_from_markdown(page.page_number, page.markdown)
                ]
            else:
                missing_pages = {
                    block.page_number for block in blocks if not block.text.strip()
                }
                if missing_pages:
                    if self.ocr is None:
                        raise ValueError(
                            "PDF contains scanned pages but no OCR provider is configured"
                        )
                    pages = await self.ocr.extract(content, content_type="application/pdf")
                    blocks = [block for block in blocks if block.text.strip()]
                    blocks.extend(
                        block
                        for page in pages
                        if page.page_number in missing_pages
                        for block in blocks_from_markdown(page.page_number, page.markdown)
                    )
            chunks = self.pdf_chunker.chunk(blocks)
            rows = [
                (chunk.page_number, chunk.chunk_index, None, None, chunk.content)
                for chunk in chunks
            ]
        elif job.source_type is SourceType.CSV:
            schema_key = Path(context.filename).stem.casefold()
            schema = self.csv_schemas.get(schema_key) or self.csv_schemas.get(job.schema_version)
            if schema is None:
                raise ValueError("CSV ingestion requires a configured CsvSchema for schema_version")
            if self.csv_dataset_loader is not None:
                await self.csv_dataset_loader.load(
                    content,
                    schema,
                    tenant_id=context.tenant_id,
                    dataset_id=context.doc_id,
                    doc_id=context.doc_id,
                    owner_id=context.owner_id,
                    visibility=context.visibility,
                    allowed_users=context.allowed_users,
                    allowed_groups=context.allowed_groups,
                    schema_version=job.schema_version,
                )
            documents = serialize_csv(content, schema, exclude_pii=True)
            rows = [
                (1, index, document.row_id, document.metadata["dataset"], document.text)
                for index, document in enumerate(documents)
            ]
        else:
            raise ValueError(f"unsupported source type: {job.source_type}")

        if not rows:
            raise ValueError("document produced no indexable chunks")
        records: list[VectorRecord] = []
        for start in range(0, len(rows), self.embedding_batch_size):
            batch = rows[start : start + self.embedding_batch_size]
            vectors = await self.embeddings.embed(
                [item[4] for item in batch],
                input_type="passage",
            )
            if len(vectors) != len(batch):
                raise RuntimeError("embedding provider returned an unexpected vector count")
            for item, vector in zip(batch, vectors, strict=True):
                page_number, chunk_index, row_id, dataset, text = item
                record_id = VectorRecord.build_id(
                    job.doc_id,
                    context.doc_version_hash,
                    page_number,
                    chunk_index,
                )
                metadata = VectorMetadata(
                    tenant_id=job.tenant_id,
                    doc_id=job.doc_id,
                    doc_version_hash=context.doc_version_hash,
                    source_type=job.source_type.value,
                    index_version=context.index_version,
                    visibility=context.visibility,
                    owner_id=context.owner_id,
                    allowed_users=context.allowed_users,
                    allowed_groups=context.allowed_groups,
                    classification=context.classification,
                    page=page_number if job.source_type is SourceType.PDF else None,
                    row_id=row_id,
                    dataset=dataset,
                    file=context.filename,
                    content=text,
                )
                if len(vector.sparse_indices) != len(vector.sparse_values):
                    raise ValueError("embedding sparse indices and values must have equal lengths")
                sparse = self.sparse_encoder.encode(text)
                records.append(
                    VectorRecord(
                        id=record_id,
                        values=vector.values,
                        sparse_indices=vector.sparse_indices or sparse.indices,
                        sparse_values=vector.sparse_values or sparse.values,
                        metadata=metadata,
                    )
                )
        await self.vector_store.upsert(job.tenant_id, records)
        chunk_ids = tuple(record.id for record in records)
        if self.chunk_manifest_writer is not None:
            await self.chunk_manifest_writer.persist(
                tenant_id=job.tenant_id,
                doc_id=job.doc_id,
                doc_version_hash=context.doc_version_hash,
                index_version=context.index_version,
                chunk_ids=chunk_ids,
            )
        return IngestResult(
            tenant_id=job.tenant_id,
            doc_id=job.doc_id,
            index_version=context.index_version,
            chunk_ids=chunk_ids,
        )
