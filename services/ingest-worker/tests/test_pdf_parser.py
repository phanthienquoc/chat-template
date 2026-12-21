from __future__ import annotations

from typing import Any

import pytest
from rag_contracts.ports.interfaces import OcrPage

from rag_ingest_worker.pdf import parser


class FakePage:
    def __init__(self, text: str) -> None:
        self.text = text

    def extract_text(self) -> str:
        return self.text


class FakeReader:
    def __init__(self, stream: Any, *, strict: bool) -> None:
        self.is_encrypted = False
        self.pages = [FakePage(text) for text in stream.getvalue().decode().split("|")]


class FakeOcrProvider:
    def __init__(self, pages: list[OcrPage]) -> None:
        self.pages = pages
        self.calls = 0

    async def extract(self, content: bytes, *, content_type: str) -> list[OcrPage]:
        assert content_type == "application/pdf"
        self.calls += 1
        return self.pages


@pytest.fixture
def fake_pdf_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parser, "PdfReader", FakeReader)


@pytest.mark.asyncio
async def test_text_layer_is_parsed_without_calling_ocr(fake_pdf_reader: None) -> None:
    provider = FakeOcrProvider([])
    result = await parser.PdfParser(provider).parse(
        b"# Overview\\n\\nText layer content", doc_id="doc-1", source_file="guide.pdf"
    )
    assert provider.calls == 0
    assert result.pages[0].extraction_method == "text"
    assert result.pages[0].page_number == 1
    assert result.pages[0].doc_id == "doc-1"
    assert result.pages[0].source_file == "guide.pdf"
    assert result.pages[0].section_title == "Overview"


@pytest.mark.asyncio
async def test_scanned_pages_use_ocr_and_keep_page_metadata(
    fake_pdf_reader: None,
) -> None:
    provider = FakeOcrProvider([OcrPage(page_number=2, markdown="# Scanned\n\nOCR text")])
    result = await parser.PdfParser(provider).parse(
        b"Text page|", doc_id="doc-2", source_file="scan.pdf"
    )
    assert provider.calls == 1
    assert [page.extraction_method for page in result.pages] == ["text", "ocr"]
    assert result.pages[1].section_title == "Scanned"
    assert result.pages[1].blocks[0].page_number == 2


@pytest.mark.asyncio
async def test_scanned_pdf_requires_ocr_provider(fake_pdf_reader: None) -> None:
    with pytest.raises(ValueError, match="no OCR provider"):
        await parser.PdfParser().parse(b"|", doc_id="doc-3", source_file="scan.pdf")


@pytest.mark.asyncio
async def test_ocr_must_return_every_scanned_page(fake_pdf_reader: None) -> None:
    provider = FakeOcrProvider([])
    with pytest.raises(ValueError, match="omitted scanned pages"):
        await parser.PdfParser(provider).parse(
            b"|", doc_id="doc-4", source_file="scan.pdf"
        )


@pytest.mark.asyncio
async def test_ocr_duplicate_or_out_of_range_pages_are_rejected(
    fake_pdf_reader: None,
) -> None:
    duplicate = FakeOcrProvider([
        OcrPage(page_number=1, markdown="first"),
        OcrPage(page_number=1, markdown="second"),
    ])
    with pytest.raises(ValueError, match="duplicate page"):
        await parser.PdfParser(duplicate).parse(
            b"|", doc_id="doc-5", source_file="scan.pdf"
        )

    out_of_range = FakeOcrProvider([OcrPage(page_number=2, markdown="bad")])
    with pytest.raises(ValueError, match="out-of-range"):
        await parser.PdfParser(out_of_range).parse(
            b"|", doc_id="doc-6", source_file="scan.pdf"
        )


@pytest.mark.asyncio
async def test_empty_pdf_and_unsafe_source_file_are_rejected(
    fake_pdf_reader: None,
) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        await parser.PdfParser().parse(b"", doc_id="doc", source_file="a.pdf")
    with pytest.raises(ValueError, match="file name"):
        await parser.PdfParser().parse(b"x", doc_id="doc", source_file="../a.pdf")
