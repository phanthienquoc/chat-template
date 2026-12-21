"""Structure-aware PDF text extraction and chunking."""

from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO
from typing import Callable, Sequence

from pypdf import PdfReader


@dataclass(frozen=True, slots=True)
class PdfBlock:
    page_number: int
    text: str
    section_title: str | None = None
    is_table: bool = False


@dataclass(frozen=True, slots=True)
class PdfChunk:
    page_number: int
    chunk_index: int
    content: str
    section_title: str | None = None
    token_count: int = 0


def blocks_from_markdown(page_number: int, markdown: str) -> list[PdfBlock]:
    """Split extracted Markdown into prose and atomic table blocks."""
    normalized = re.sub(r"\n{3,}", "\n\n", markdown).strip()
    blocks: list[PdfBlock] = []
    current_section: str | None = None
    for paragraph in re.split(r"\n\s*\n", normalized):
        text = paragraph.strip()
        if not text:
            continue
        heading = re.match(r"^#{1,6}\s+(.+)$", text.splitlines()[0])
        if heading:
            current_section = heading.group(1).strip()
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        is_table = len(lines) >= 2 and sum("|" in line for line in lines) >= 2
        blocks.append(
            PdfBlock(
                page_number=page_number,
                text=text,
                section_title=current_section,
                is_table=is_table,
            )
        )
    return blocks


def extract_pdf_blocks(content: bytes) -> list[PdfBlock]:
    """Extract text-layer content page by page. Scanned pages require an OCR adapter."""
    if not content:
        raise ValueError("PDF content must not be empty")
    reader = PdfReader(BytesIO(content), strict=True)
    blocks: list[PdfBlock] = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        page_blocks = blocks_from_markdown(page_number, text)
        if page_blocks:
            blocks.extend(page_blocks)
        else:
            blocks.append(PdfBlock(page_number=page_number, text=""))
    return blocks


class PdfChunker:
    """Chunk prose at paragraph boundaries while keeping markdown tables atomic."""

    def __init__(
        self,
        *,
        min_tokens: int = 400,
        max_tokens: int = 800,
        overlap_ratio: float = 0.125,
        token_counter: Callable[[str], int] | None = None,
    ) -> None:
        if min_tokens < 1 or max_tokens < min_tokens:
            raise ValueError("require 1 <= min_tokens <= max_tokens")
        if not 0 <= overlap_ratio <= 0.2:
            raise ValueError("overlap_ratio must be between 0 and 0.2")
        self.min_tokens = min_tokens
        self.max_tokens = max_tokens
        self.overlap_tokens = int(max_tokens * overlap_ratio)
        self.token_counter = token_counter or self._approximate_tokens

    @staticmethod
    def _approximate_tokens(text: str) -> int:
        # Conservative word/punctuation approximation; replaceable by model tokenizer.
        return len(re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE))

    def _split_oversized_prose(self, text: str) -> list[str]:
        words = text.split()
        if self.token_counter(text) <= self.max_tokens:
            return [text]
        if re.match(r"^\\s*(?:#{1,6}\\s+)?(?:\\d+(?:\\.\\d+)*[.)]?|[A-Z][.)])\\s+\\S", text):
            return [text]
        pieces: list[str] = []
        current: list[str] = []
        for word in words:
            candidate = " ".join([*current, word])
            if current and self.token_counter(candidate) > self.max_tokens:
                pieces.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            pieces.append(" ".join(current))
        return pieces

    def chunk(self, blocks: Sequence[PdfBlock]) -> list[PdfChunk]:
        chunks: list[PdfChunk] = []
        current: list[PdfBlock] = []
        current_tokens = 0

        def emit() -> None:
            if not current:
                return
            content = "\n\n".join(block.text for block in current)
            chunks.append(
                PdfChunk(
                    page_number=current[0].page_number,
                    chunk_index=len(chunks),
                    content=content,
                    section_title=next(
                        (block.section_title for block in current if block.section_title),
                        None,
                    ),
                    token_count=self.token_counter(content),
                )
            )

        for block in blocks:
            if block.page_number < 1 or not block.text.strip():
                continue
            units = [block.text] if block.is_table else [
                piece.strip()
                for paragraph in re.split(r"\n\s*\n", block.text)
                if paragraph.strip()
                for piece in self._split_oversized_prose(paragraph.strip())
            ]
            for unit in units:
                unit_block = PdfBlock(
                    page_number=block.page_number,
                    text=unit,
                    section_title=block.section_title,
                    is_table=block.is_table,
                )
                unit_tokens = self.token_counter(unit)
                if current and current_tokens + unit_tokens > self.max_tokens:
                    previous = current[-1]
                    emit()
                    overlap = ""
                    if not previous.is_table and not unit_block.is_table and self.overlap_tokens:
                        tail = previous.text.split()[-self.overlap_tokens:]
                        while tail and self.token_counter(
                            " ".join(tail) + "\n\n" + unit
                        ) > self.max_tokens:
                            tail.pop(0)
                        overlap = " ".join(tail)
                    current.clear()
                    current_tokens = 0
                    if overlap:
                        overlap_block = PdfBlock(
                            page_number=previous.page_number,
                            text=overlap,
                            section_title=previous.section_title,
                        )
                        current.append(overlap_block)
                        current_tokens = self.token_counter(overlap)
                current.append(unit_block)
                current_tokens += unit_tokens
                if unit_block.is_table and current_tokens > self.max_tokens:
                    emit()
                    current.clear()
                    current_tokens = 0
        emit()
        return chunks
