"""Lightweight PDF metadata helpers shared by ingestion quota accounting."""

from __future__ import annotations

from io import BytesIO

from pypdf import PdfReader


def count_pdf_pages(content: bytes) -> int:
    if not content:
        raise ValueError("PDF content must not be empty")
    reader = PdfReader(BytesIO(content), strict=True)
    page_count = len(reader.pages)
    if page_count < 1:
        raise ValueError("PDF must contain at least one page")
    return page_count
