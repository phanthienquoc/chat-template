from rag_core.chunking.pdf import PdfBlock, PdfChunker, blocks_from_markdown


def test_chunker_keeps_markdown_table_atomic():
    table = "| id | value |\n| --- | --- |\n| 1 | 10 |\n| 2 | 20 |"
    chunker = PdfChunker(min_tokens=1, max_tokens=5, overlap_ratio=0)
    chunks = chunker.chunk([
        PdfBlock(page_number=1, text="Short introduction."),
        PdfBlock(page_number=1, text=table, is_table=True),
        PdfBlock(page_number=2, text="Another paragraph."),
    ])
    assert any(chunk.content == table for chunk in chunks)


def test_chunker_splits_long_prose_and_preserves_page_metadata():
    chunker = PdfChunker(min_tokens=1, max_tokens=4, overlap_ratio=0)
    chunks = chunker.chunk([PdfBlock(page_number=3, section_title="Overview", text="one two three four five six seven eight")])
    assert len(chunks) >= 2
    assert all(chunk.page_number == 3 for chunk in chunks)
    assert all(chunk.section_title == "Overview" for chunk in chunks)


def test_chunker_rejects_invalid_configuration():
    import pytest

    with pytest.raises(ValueError):
        PdfChunker(min_tokens=10, max_tokens=5)


def test_markdown_extraction_preserves_table_as_atomic_block():
    blocks = blocks_from_markdown(
        2,
        "# Revenue\n\nSummary paragraph.\n\n| month | total |\n| --- | --- |\n| Jan | 10 |",
    )
    assert blocks[0].section_title == "Revenue"
    assert not blocks[0].is_table
    assert blocks[1].is_table
    assert blocks[1].page_number == 2


def test_chunker_keeps_numbered_sections_atomic_even_when_oversized():
    section = "2.1 Access policy\n" + " ".join(f"term{i}" for i in range(30))
    chunker = PdfChunker(min_tokens=1, max_tokens=5, overlap_ratio=0)
    chunks = chunker.chunk([PdfBlock(page_number=4, text=section)])
    assert len(chunks) == 1
    assert chunks[0].content == section
    assert chunks[0].page_number == 4

def test_chunker_does_not_apply_overlap_across_table_boundary():
    table = "| id | value |\n| --- | --- |\n| 1 | alpha |"
    chunker = PdfChunker(min_tokens=1, max_tokens=4, overlap_ratio=0.15)
    chunks = chunker.chunk([
        PdfBlock(page_number=1, text="one two three four", section_title="Data"),
        PdfBlock(page_number=1, text=table, section_title="Data", is_table=True),
        PdfBlock(page_number=1, text="five six seven eight", section_title="Data"),
    ])
    table_chunks = [chunk for chunk in chunks if table in chunk.content]
    assert len(table_chunks) == 1
    assert table_chunks[0].content.count(table) == 1
