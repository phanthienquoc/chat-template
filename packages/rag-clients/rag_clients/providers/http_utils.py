"""Shared HTTP error mapping for external model providers."""

from __future__ import annotations

import httpx

from rag_contracts.ports.errors import (
    ContentBlocked,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
)


def raise_provider_error(response: httpx.Response) -> None:
    if response.is_success:
        return
    detail = response.text[:500]
    lowered = detail.casefold()
    if response.status_code == 429:
        raise ProviderRateLimited("Provider rate limit exceeded")
    if response.status_code >= 500:
        raise ProviderUnavailable(f"Provider server error: {response.status_code}")
    if "content_filter" in lowered or "safety" in lowered or "content_block" in lowered:
        raise ContentBlocked("Provider blocked the content")
    raise ProviderError(f"Provider request failed: {response.status_code}: {detail}")


def map_transport_error(error: httpx.HTTPError) -> ProviderUnavailable:
    return ProviderUnavailable("Provider request failed or timed out")
