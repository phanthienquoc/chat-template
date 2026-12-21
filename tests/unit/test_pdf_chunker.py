from rag_core.chunking.pdf import PdfBlock, PdfChunker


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
