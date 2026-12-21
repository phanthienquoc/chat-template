"""Amazon Textract OCR adapter for scanned PDF pages."""

from __future__ import annotations

import asyncio
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from rag_contracts.ports.errors import ProviderError, ProviderRateLimited, ProviderUnavailable
from rag_contracts.ports.interfaces import OcrPage


class TextractOcrProvider:
    def __init__(self, *, client: Any, max_inline_bytes: int = 10 * 1024 * 1024) -> None:
        if max_inline_bytes < 1:
            raise ValueError("max_inline_bytes must be positive")
        self.client = client
        self.max_inline_bytes = max_inline_bytes

    async def extract(self, content: bytes, *, content_type: str) -> list[OcrPage]:
        if content_type != "application/pdf":
            raise ValueError("Textract OCR currently accepts application/pdf only")
        if not content:
            raise ValueError("PDF content must not be empty")
        if len(content) > self.max_inline_bytes:
            raise ValueError(
                "PDF exceeds Textract synchronous size limit; use the asynchronous S3 OCR path"
            )
        try:
            response = await asyncio.to_thread(
                self.client.detect_document_text,
                Document={"Bytes": content},
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
            if status_code == 429 or code in {"ThrottlingException", "ProvisionedThroughputExceededException"}:
                raise ProviderRateLimited("Textract rate limit exceeded") from exc
            if status_code >= 500:
                raise ProviderUnavailable("Textract is temporarily unavailable") from exc
            raise ProviderError(f"Textract request failed: {code}") from exc
        except BotoCoreError as exc:
            raise ProviderUnavailable("Textract transport failed") from exc

        pages: dict[int, list[str]] = {}
        for block in response.get("Blocks", []):
            if block.get("BlockType") != "LINE":
                continue
            line = block.get("Text")
            page_number = int(block.get("Page", 1))
            if isinstance(line, str) and line.strip():
                pages.setdefault(page_number, []).append(line.strip())
        return [
            OcrPage(page_number=page, markdown="\n".join(lines))
            for page, lines in sorted(pages.items())
        ]
