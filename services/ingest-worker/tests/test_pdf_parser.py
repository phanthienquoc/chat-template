from __future__ import annotations

from io import BytesIO

import pytest
from pypdf import PdfWriter
from rag_contracts.ports.interfaces import OcrPage

from rag_ingest_worker.pdf.parser import PdfParser


class FakeOcrProvider:
    def __init__(self, pages: list[OcrPage]) -> None:
        self.pages = pages
        self.calls = 0

    async def extract(self, content: bytes, *, content_type: str) -> list[OcrPage]:
        assert content_type == "application/pdf"
        self.calls += 1
        return self.pages


def make_pdf(page_texts: list[str | None]) -> bytes:
    writer = PdfWriter()
    for text in page_texts:
        page = writer.add_blank_page(width=300, height=300)
        if text:
            from reportlab.pdfgen.canvas import Canvas

            buffer = BytesIO()
            canvas = Canvas(buffer)
            canvas.drawString(20, 200, text)
            canvas.save()
            from pypdf import PdfReader

            source = PdfReader(BytesIO(buffer.getvalue())).pages[0]
            page.merge_page(source)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.asyncio
async def test_text_layer_is_parsed_without_calling_ocr() -> None:
    provider = FakeOcrProvider([])
    result = await PdfParser(provider).parse(
        make_pdf(["# Overview\n\nText layer content"]),
        doc_id="doc-1",
        source_file="guide.pdf",
    )
    assert provider.calls == 0
    assert result.pages[0].extraction_method == "text"
    assert result.pages[0].page_number == 1
    assert result.pages[0].doc_id == "doc-1"
    assert result.pages[0].source_file == "guide.pdf"
    assert result.pages[0].section_title == "Overview"


@pytest.mark.asyncio
async def test_scanned_pages_use_ocr_and_keep_page_metadata() -> None:
    provider = FakeOcrProvider([OcrPage(page_number=2, markdown="# Scanned\n\nOCR text")])
    result = await PdfParser(provider).parse(
        make_pdf(["Text page", None]),
        doc_id="doc-2",
        source_file="scan.pdf",
    )
    assert provider.calls == 1
    assert [page.extraction_method for page in result.pages] == ["text", "ocr"]
    assert result.pages[1].section_title == "Scanned"
    assert result.pages[1].blocks[0].page_number == 2


@pytest.mark.asyncio
async def test_scanned_pdf_requires_ocr_provider() -> None:
    with pytest.raises(ValueError, match="no OCR provider"):
        await PdfParser().parse(make_pdf([None]), doc_id="doc-3", source_file="scan.pdf")


@pytest.mark.asyncio
async def test_ocr_must_return_every_scanned_page() -> None:
    provider = FakeOcrProvider([])
    with pytest.raises(ValueError, match="omitted scanned pages"):
        await PdfParser(provider).parse(
            make_pdf([None]), doc_id="doc-4", source_file="scan.pdf"
        )


@pytest.mark.asyncio
async def test_ocr_duplicate_or_out_of_range_pages_are_rejected() -> None:
    duplicate = FakeOcrProvider([
        OcrPage(page_number=1, markdown="first"),
        OcrPage(page_number=1, markdown="second"),
    ])
    with pytest.raises(ValueError, match="duplicate page"):
        await PdfParser(duplicate).parse(
            make_pdf([None]), doc_id="doc-5", source_file="scan.pdf"
        )

    out_of_range = FakeOcrProvider([OcrPage(page_number=2, markdown="bad")])
    with pytest.raises(ValueError, match="out-of-range"):
        await PdfParser(out_of_range).parse(
            make_pdf([None]), doc_id="doc-6", source_file="scan.pdf"
        )


@pytest.mark.asyncio
async def test_empty_pdf_and_unsafe_source_file_are_rejected() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        await PdfParser().parse(b"", doc_id="doc", source_file="a.pdf")
    with pytest.raises(ValueError, match="file name"):
        await PdfParser().parse(
            make_pdf(["text"]), doc_id="doc", source_file="../a.pdf"
        )
