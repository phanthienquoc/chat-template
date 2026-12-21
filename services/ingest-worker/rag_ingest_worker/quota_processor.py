"""Tenant-scoped OCR page quota wrapper around the existing ingest processor."""

from __future__ import annotations

from collections.abc import Sequence
from contextvars import ContextVar
from typing import Any

from rag_contracts.events import IngestJob
from rag_contracts.models import DocumentIngestContext
from rag_contracts.ports.interfaces import OcrPage, OcrProvider
from rag_core.pdf_metadata import count_pdf_pages
from rag_core.quotas import OcrPageReservation, TenantQuotaManager
from rag_ingest_worker.processor import IngestResult, RagIngestProcessor


_ingest_quota_context: ContextVar[tuple[str, str] | None] = ContextVar(
    "rag_ingest_quota_context", default=None
)


class QuotaAwareOcrProvider:
    def __init__(
        self,
        *,
        delegate: OcrProvider,
        quota_manager: TenantQuotaManager,
    ) -> None:
        self.delegate = delegate
        self.quota_manager = quota_manager

    async def extract(self, content: bytes, *, content_type: str) -> Sequence[OcrPage]:
        if content_type != "application/pdf":
            raise ValueError("OCR page quotas currently support PDF documents only")
        context = _ingest_quota_context.get()
        if context is None:
            raise PermissionError(
                "verified tenant context is required for OCR quota accounting"
            )
        tenant_id, idempotency_key = context
        pages = count_pdf_pages(content)
        reservation: OcrPageReservation = await self.quota_manager.reserve_ocr_pages(
            tenant_id,
            pages,
            idempotency_key=idempotency_key,
        )
        try:
            return await self.delegate.extract(content, content_type=content_type)
        except Exception:
            if not reservation.already_consumed:
                await self.quota_manager.release_ocr_pages(reservation)
            raise


class QuotaAwareRagIngestProcessor(RagIngestProcessor):
    """Set trusted job scope for OCR calls without changing the core PDF pipeline."""

    def __init__(
        self,
        *,
        quota_manager: TenantQuotaManager,
        ocr: OcrProvider,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            ocr=QuotaAwareOcrProvider(delegate=ocr, quota_manager=quota_manager),
            **kwargs,
        )

    async def process(
        self,
        job: IngestJob,
        *,
        context: DocumentIngestContext | None = None,
    ) -> IngestResult:
        if context is not None and context.tenant_id != job.tenant_id:
            raise PermissionError("ingest job and document context tenant IDs do not match")
        token = _ingest_quota_context.set((job.tenant_id, job.idempotency_key))
        try:
            return await super().process(job, context=context)
        finally:
            _ingest_quota_context.reset(token)
