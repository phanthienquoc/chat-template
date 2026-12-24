"""Bounded query-api client for the trusted doc-service boundary."""

from __future__ import annotations

import asyncio
import json
from typing import TypeVar
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from rag_contracts.auth import TenantContext
from rag_contracts.mcp_http import (
    AccessibleSourcesResponse,
    CsvSchemaResponse,
    DocumentMetadataResponse,
    DocumentPageResponse,
)
from rag_contracts.models import ContractModel
from rag_core.observability import propagation_headers

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 256 * 1024
TOTAL_DEADLINE_SECONDS = 35.0

ResponseT = TypeVar("ResponseT", bound=ContractModel)


class DocServiceUnavailable(RuntimeError):
    """The internal document service failed or returned an invalid response."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class DocServiceClient:
    """Call only authenticated internal doc-service routes with verified identity."""

    def __init__(
        self,
        *,
        base_url: str,
        service_token: str,
        client: httpx.AsyncClient,
    ) -> None:
        if not base_url.startswith("https://") and not base_url.startswith("http://"):
            raise ValueError("doc-service base_url must be an absolute HTTP URL")
        if not service_token:
            raise ValueError("doc-service service token is required")
        self._base_url = base_url.rstrip("/")
        self._service_token = service_token
        self._client = client

    @staticmethod
    def _identity_headers(tenant: TenantContext) -> dict[str, str]:
        if not tenant.tenant_id or not tenant.subject:
            raise ValueError("verified tenant identity is required")
        return {
            "x-rag-tenant-id": tenant.tenant_id,
            "x-rag-principal-id": tenant.subject,
        }

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        tenant: TenantContext,
        response_model: type[ResponseT],
        params: dict[str, str] | None = None,
        payload: dict[str, object] | None = None,
    ) -> ResponseT:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("internal path must be an absolute path")
        body = None if payload is None else json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        if body is not None and len(body) > MAX_REQUEST_BYTES:
            raise ValueError("internal request body exceeds 64 KiB")
        headers = {
            "authorization": f"Bearer {self._service_token}",
            "accept": "application/json",
            **self._identity_headers(tenant),
            **propagation_headers(),
        }
        if body is not None:
            headers["content-type"] = "application/json"
        try:
            async with asyncio.timeout(TOTAL_DEADLINE_SECONDS):
                async with self._client.stream(
                    method.upper(),
                    f"{self._base_url}{path}",
                    params=params,
                    timeout=httpx.Timeout(connect=3.0, read=30.0, write=3.0, pool=3.0),
                    content=body,
                    headers=headers,
                ) as response:
                    if not 200 <= response.status_code < 300:
                        # Never let HTTPStatusError escape: its request/response context may
                        # contain downstream URLs, query parameters or body details.
                        if response.status_code >= 500:
                            message = "doc-service is unavailable"
                        else:
                            message = (
                                "doc-service rejected the internal request "
                                f"(HTTP {response.status_code})"
                            )
                        raise DocServiceUnavailable(message, status_code=response.status_code)
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_RESPONSE_BYTES:
                            raise DocServiceUnavailable("doc-service response exceeds 256 KiB")
                        chunks.append(chunk)
                    try:
                        return response_model.model_validate_json(
                            b"".join(chunks), strict=True
                        )
                    except ValidationError as exc:
                        raise DocServiceUnavailable(
                            "doc-service returned an invalid response contract"
                        ) from exc
        except (httpx.TimeoutException, httpx.TransportError, TimeoutError) as exc:
            raise DocServiceUnavailable("doc-service request failed") from exc

    async def list_sources(
        self, *, tenant: TenantContext, source_type: str | None = None
    ) -> AccessibleSourcesResponse:
        params = {} if source_type is None else {"source_type": source_type}
        return await self.request_json(
            "GET",
            "/internal/v1/mcp/sources",
            tenant=tenant,
            response_model=AccessibleSourcesResponse,
            params=params,
        )

    async def document_metadata(
        self, *, tenant: TenantContext, doc_id: str
    ) -> DocumentMetadataResponse:
        return await self.request_json(
            "GET",
            f"/internal/v1/mcp/documents/{quote(doc_id, safe='')}/metadata",
            tenant=tenant,
            response_model=DocumentMetadataResponse,
        )

    async def document_page(
        self, *, tenant: TenantContext, doc_id: str, page_number: int
    ) -> DocumentPageResponse:
        if page_number < 1:
            raise ValueError("page_number must be >= 1")
        return await self.request_json(
            "GET",
            f"/internal/v1/mcp/documents/{quote(doc_id, safe='')}/pages/{page_number}",
            tenant=tenant,
            response_model=DocumentPageResponse,
        )

    async def csv_schema(
        self, *, tenant: TenantContext, dataset_id: str
    ) -> CsvSchemaResponse:
        return await self.request_json(
            "GET",
            f"/internal/v1/mcp/csv-datasets/{quote(dataset_id, safe='')}/schema",
            tenant=tenant,
            response_model=CsvSchemaResponse,
        )
