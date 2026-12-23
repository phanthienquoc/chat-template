from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath

from pypdf import PdfReader

from rag_contracts.ports.interfaces import OcrProvider
from rag_core.chunking.pdf import PdfBlock, blocks_from_markdown


@dataclass(frozen=True, slots=True)
class PdfPage:
    doc_id: str
    source_file: str
    page_number: int
    section_title: str | None
    markdown: str
    blocks: tuple[PdfBlock, ...]
    extraction_method: str


@dataclass(frozen=True, slots=True)
class PdfParseResult:
    doc_id: str
    source_file: str
    pages: tuple[PdfPage, ...]

    @property
    def blocks(self) -> tuple[PdfBlock, ...]:
        return tuple(block for page in self.pages for block in page.blocks)


class PdfParser:
    def __init__(self, ocr_provider: OcrProvider | None = None) -> None:
        self.ocr_provider = ocr_provider

    async def parse(
        self,
        content: bytes,
        *,
        doc_id: str,
        source_file: str,
    ) -> PdfParseResult:
        if not content:
            raise ValueError("PDF content must not be empty")
        if not doc_id.strip():
            raise ValueError("doc_id must not be empty")
        if not source_file.strip():
            raise ValueError("source_file must not be empty")
        if PurePosixPath(source_file).name != source_file:
            raise ValueError("source_file must be a file name, not a path")

        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise ValueError("encrypted PDFs are not supported")
        text_by_page = {
            page_number: (page.extract_text() or "").strip()
            for page_number, page in enumerate(reader.pages, start=1)
        }
        scanned_pages = {
            page_number for page_number, text in text_by_page.items() if not text
        }

        ocr_by_page: dict[int, str] = {}
        if scanned_pages:
            if self.ocr_provider is None:
                raise ValueError(
                    f"PDF contains scanned pages {sorted(scanned_pages)} but no OCR provider is configured"
                )
            ocr_pages = await self.ocr_provider.extract(
                content, content_type="application/pdf"
            )
            for page in ocr_pages:
                if page.page_number < 1 or page.page_number > len(reader.pages):
                    raise ValueError(f"OCR returned out-of-range page {page.page_number}")
                if page.page_number in ocr_by_page:
                    raise ValueError(f"OCR returned duplicate page {page.page_number}")
                ocr_by_page[page.page_number] = page.markdown.strip()

            missing = scanned_pages.difference(ocr_by_page)
            if missing:
                raise ValueError(f"OCR response omitted scanned pages {sorted(missing)}")

        parsed_pages: list[PdfPage] = []
        for page_number, text in text_by_page.items():
            extraction_method = "text"
            markdown = text
            if page_number in scanned_pages:
                markdown = ocr_by_page[page_number]
                extraction_method = "ocr"
            blocks = tuple(blocks_from_markdown(page_number, markdown)) if markdown else ()
            section_title = next(
                (block.section_title for block in reversed(blocks) if block.section_title),
                None,
            )
            parsed_pages.append(
                PdfPage(
                    doc_id=doc_id,
                    source_file=source_file,
                    page_number=page_number,
                    section_title=section_title,
                    markdown=markdown,
                    blocks=blocks,
                    extraction_method=extraction_method,
                )
            )

        return PdfParseResult(
            doc_id=doc_id,
            source_file=source_file,
            pages=tuple(parsed_pages),
        )
