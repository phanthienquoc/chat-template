import pytest

from rag_clients.providers.textract import TextractOcrProvider


class StubTextract:
    def detect_document_text(self, *, Document):
        assert Document["Bytes"] == b"%PDF"
        return {
            "Blocks": [
                {"BlockType": "LINE", "Page": 2, "Text": "Second page"},
                {"BlockType": "WORD", "Page": 1, "Text": "ignored"},
                {"BlockType": "LINE", "Page": 1, "Text": "First page"},
            ]
        }


@pytest.mark.asyncio
async def test_textract_groups_lines_by_page():
    provider = TextractOcrProvider(client=StubTextract())
    pages = await provider.extract(b"%PDF", content_type="application/pdf")
    assert [(page.page_number, page.markdown) for page in pages] == [
        (1, "First page"), (2, "Second page")
    ]


@pytest.mark.asyncio
async def test_textract_rejects_non_pdf_content():
    provider = TextractOcrProvider(client=StubTextract())
    with pytest.raises(ValueError, match="application/pdf"):
        await provider.extract(b"data", content_type="text/csv")


@pytest.mark.asyncio
async def test_textract_rejects_oversized_inline_document():
    provider = TextractOcrProvider(client=StubTextract(), max_inline_bytes=3)
    with pytest.raises(ValueError, match="synchronous size limit"):
        await provider.extract(b"%PDF", content_type="application/pdf")
