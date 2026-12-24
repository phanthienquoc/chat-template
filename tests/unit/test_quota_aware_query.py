import pytest
from fastapi import HTTPException

from rag_contracts.auth import TenantContext
from rag_contracts.ports.interfaces import LlmResult
from rag_core.quotas import QuotaUsage, TenantQuotaManager
from rag_core.retrieval.router import QueryIntent
from rag_query_api.quota import QuotaAwareLlmProvider, QuotaAwareRagQueryService
from rag_query_api.service import QueryResult


class FakeQuotaStore:
    def __init__(self):
        self.counters = {}
        self.idempotency = {}

    async def consume(self, key, amount, *, limit, ttl_seconds, idempotency_key=None):
        if idempotency_key and idempotency_key in self.idempotency:
            return QuotaUsage(
                self.counters.get(key, 0), True, ttl_seconds, already_consumed=True
            )
        used = self.counters.get(key, 0)
        if used + amount > limit:
            return QuotaUsage(used, False, ttl_seconds)
        self.counters[key] = used + amount
        if idempotency_key:
            self.idempotency[idempotency_key] = amount
        return QuotaUsage(self.counters[key], True, ttl_seconds)

    async def release(self, key, idempotency_key):
        amount = self.idempotency.pop(idempotency_key, 0)
        self.counters[key] = max(0, self.counters.get(key, 0) - amount)



class FakeLlm:
    async def generate(
        self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048
    ):
        return LlmResult(text="grounded answer", model="test")


class FakeDelegate:
    def __init__(self, llm):
        self.retriever = object()
        self.llm = llm
        self.active_index = "v1"
        self.analytical_handler = None
        self.cache = None
        self.cache_ttl_seconds = 0

    async def query(self, question, *, tenant, top_k=5, filters=None):
        await self.llm.generate(
            question,
            system_prompt="system",
            temperature=0,
            max_tokens=10,
        )
        return QueryResult(
            answer="grounded answer",
            citations=(),
            intent=QueryIntent.SEMANTIC,
            index_version="v1",
        )


def tenant():
    return TenantContext(
        issuer="issuer",
        subject="user-a",
        tenant_id="tenant-a",
        audience="query-api",
        scopes=frozenset({"rag:read"}),
    )


@pytest.mark.asyncio
async def test_query_wrapper_counts_rpm_and_estimated_tpm():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(
        store=store, rpm_limit=5, tpm_limit=1000, clock=lambda: 120.0
    )
    llm = QuotaAwareLlmProvider(delegate=FakeLlm(), quota_manager=manager)
    service = QuotaAwareRagQueryService(
        delegate=FakeDelegate(llm), quota_manager=manager
    )
    result = await service.query("question", tenant=tenant())
    assert result.answer == "grounded answer"
    assert any(key.startswith("quota:rpm:") for key in store.counters)
    assert any(key.startswith("quota:tpm:") for key in store.counters)


@pytest.mark.asyncio
async def test_query_wrapper_returns_429_when_rpm_limit_is_exceeded():
    manager = TenantQuotaManager(
        store=FakeQuotaStore(), rpm_limit=1, tpm_limit=1000, clock=lambda: 120.0
    )
    llm = QuotaAwareLlmProvider(delegate=FakeLlm(), quota_manager=manager)
    service = QuotaAwareRagQueryService(
        delegate=FakeDelegate(llm), quota_manager=manager
    )
    await service.query("first", tenant=tenant())
    with pytest.raises(HTTPException) as error:
        await service.query("second", tenant=tenant())
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "60"


@pytest.mark.asyncio
async def test_query_wrapper_returns_429_before_llm_when_tpm_is_exhausted():
    manager = TenantQuotaManager(
        store=FakeQuotaStore(), rpm_limit=5, tpm_limit=1, clock=lambda: 120.0
    )
    llm = QuotaAwareLlmProvider(delegate=FakeLlm(), quota_manager=manager)
    service = QuotaAwareRagQueryService(
        delegate=FakeDelegate(llm), quota_manager=manager
    )
    with pytest.raises(HTTPException) as error:
        await service.query("question", tenant=tenant())
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "60"

@pytest.mark.asyncio
async def test_quota_provider_preserves_cancellation_when_delegate_aclose_fails():
    import asyncio
    from rag_contracts.ports.interfaces import LlmStreamDelta
    from rag_query_api.quota import _current_tenant_id

    class BrokenCloseLlm(FakeLlm):
        async def stream(self, *args, **kwargs):
            try:
                yield LlmStreamDelta(text="partial")
                await asyncio.Event().wait()
            finally:
                raise RuntimeError("secondary delegate close failure")

    manager = TenantQuotaManager(
        store=FakeQuotaStore(), rpm_limit=5, tpm_limit=1000, clock=lambda: 120.0
    )
    token = _current_tenant_id.set("tenant-a")
    try:
        provider = QuotaAwareLlmProvider(delegate=BrokenCloseLlm(), quota_manager=manager)
        received_delta = asyncio.Event()

        async def consume():
            async for _event in provider.stream("question", max_tokens=10):
                received_delta.set()

        task = asyncio.create_task(consume())
        await asyncio.wait_for(received_delta.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        _current_tenant_id.reset(token)
