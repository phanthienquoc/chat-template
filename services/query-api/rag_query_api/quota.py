"""Tenant quota wrappers for query API request and LLM token accounting."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextvars import ContextVar
import logging
import sys
from typing import Any

from fastapi import HTTPException

from rag_contracts.auth import TenantContext
from rag_contracts.ports.errors import ProviderError
from rag_contracts.ports.interfaces import LlmProvider, LlmResult, LlmStreamEvent
from rag_core.quotas import TenantQuotaExceeded, TenantQuotaManager
from rag_query_api.service import QueryResult, RagQueryService


logger = logging.getLogger(__name__)

_current_tenant_id: ContextVar[str | None] = ContextVar(
    "rag_quota_tenant_id", default=None
)


def _quota_http_error(exc: TenantQuotaExceeded) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail=f"Tenant quota exceeded: {exc.resource}",
        headers={"Retry-After": str(exc.retry_after_seconds)},
    )


class QuotaAwareLlmProvider:
    """Reserve estimated input plus maximum-output tokens before each provider call."""

    def __init__(
        self, *, delegate: LlmProvider, quota_manager: TenantQuotaManager
    ) -> None:
        self.delegate = delegate
        self.quota_manager = quota_manager

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> LlmResult:
        tenant_id = _current_tenant_id.get()
        if not tenant_id:
            raise PermissionError("tenant quota context is required for LLM generation")
        estimated_tokens = max(
            1, (len(prompt) + len(system_prompt or "") + 3) // 4
        ) + max_tokens
        try:
            await self.quota_manager.consume_tokens(tenant_id, estimated_tokens)
        except TenantQuotaExceeded as exc:
            raise _quota_http_error(exc) from exc
        return await self.delegate.generate(
            prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    async def stream(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LlmStreamEvent]:
        tenant_id = _current_tenant_id.get()
        if not tenant_id:
            raise PermissionError("tenant quota context is required for LLM streaming")
        estimated_tokens = max(
            1, (len(prompt) + len(system_prompt or "") + 3) // 4
        ) + max_tokens
        try:
            await self.quota_manager.consume_tokens(tenant_id, estimated_tokens)
        except TenantQuotaExceeded as exc:
            raise _quota_http_error(exc) from exc
        provider_stream = self.delegate.stream(
            prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            async for event in provider_stream:
                yield event
        finally:
            active_exception = sys.exc_info()[0] is not None
            close = getattr(provider_stream, "aclose", None)
            if callable(close):
                try:
                    await close()
                except Exception as close_error:
                    logger.warning(
                        "LLM provider cleanup failed (%s)",
                        type(close_error).__name__,
                    )
                    if not active_exception:
                        raise ProviderError("LLM provider cleanup failed") from None


class QuotaAwareRagQueryService(RagQueryService):
    """Count one RPM unit per authenticated request, including cache hits."""

    def __init__(
        self,
        *,
        delegate: RagQueryService,
        quota_manager: TenantQuotaManager,
    ) -> None:
        super().__init__(
            retriever=delegate.retriever,
            llm=delegate.llm,
            active_index=delegate.active_index,
            analytical_handler=delegate.analytical_handler,
            cache=delegate.cache,
            cache_ttl_seconds=delegate.cache_ttl_seconds,
            tenant_config_store=getattr(delegate, "tenant_config_store", None),
        )
        self.delegate = delegate
        self.quota_manager = quota_manager

    async def query(
        self,
        question: str,
        *,
        tenant: TenantContext,
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> QueryResult:
        try:
            await self.quota_manager.consume_request(tenant.tenant_id)
        except TenantQuotaExceeded as exc:
            raise _quota_http_error(exc) from exc
        token = _current_tenant_id.set(tenant.tenant_id)
        try:
            return await self.delegate.query(
                question,
                tenant=tenant,
                top_k=top_k,
                filters=filters,
            )
        finally:
            _current_tenant_id.reset(token)


    async def stream_query(
        self,
        question: str,
        *,
        tenant: TenantContext,
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        try:
            await self.quota_manager.consume_request(tenant.tenant_id)
        except TenantQuotaExceeded as exc:
            raise _quota_http_error(exc) from exc
        token = _current_tenant_id.set(tenant.tenant_id)
        try:
            async for event in self.delegate.stream_query(
                question,
                tenant=tenant,
                top_k=top_k,
                filters=filters,
            ):
                yield event
        finally:
            _current_tenant_id.reset(token)
