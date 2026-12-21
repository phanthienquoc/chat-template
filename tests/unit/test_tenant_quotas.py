import pytest

from rag_core.quotas import QuotaUsage, TenantQuotaExceeded, TenantQuotaManager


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



@pytest.mark.asyncio
async def test_rpm_is_fixed_window_and_isolated_by_tenant():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, rpm_limit=2, clock=lambda: 120.0)
    await manager.consume_request("tenant-a")
    await manager.consume_request("tenant-a")
    with pytest.raises(TenantQuotaExceeded) as error:
        await manager.consume_request("tenant-a")
    assert error.value.resource == "requests_per_minute"
    assert error.value.retry_after_seconds == 60
    await manager.consume_request("tenant-b")


@pytest.mark.asyncio
async def test_tpm_quota_rejects_estimated_tokens_before_provider_call():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, tpm_limit=100, clock=lambda: 120.0)
    await manager.consume_tokens("tenant-a", 60)
    with pytest.raises(TenantQuotaExceeded) as error:
        await manager.consume_tokens("tenant-a", 50)
    assert error.value.resource == "tokens_per_minute"
    assert error.value.retry_after_seconds == 60


@pytest.mark.asyncio
async def test_monthly_ocr_reservation_is_idempotent_and_can_be_released():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, ocr_pages_monthly_limit=10)
    first = await manager.reserve_ocr_pages(
        "tenant-a", 4, idempotency_key="tenant-a:doc-1:v1"
    )
    second = await manager.reserve_ocr_pages(
        "tenant-a", 4, idempotency_key="tenant-a:doc-1:v1"
    )
    assert first.quota_key == second.quota_key
    assert first.pages == second.pages == 4
    assert second.already_consumed is True
    assert store.counters[first.quota_key] == 4
    await manager.release_ocr_pages(first)
    assert store.counters[first.quota_key] == 0
    assert first.idempotency_key not in store.idempotency


@pytest.mark.asyncio
async def test_monthly_ocr_limit_rejects_before_textract_work():
    store = FakeQuotaStore()
    manager = TenantQuotaManager(store=store, ocr_pages_monthly_limit=5)
    await manager.reserve_ocr_pages("tenant-a", 4, idempotency_key="job-1")
    with pytest.raises(TenantQuotaExceeded) as error:
        await manager.reserve_ocr_pages("tenant-a", 2, idempotency_key="job-2")
    assert error.value.resource == "ocr_pages_per_month"
    assert error.value.retry_after_seconds > 0


@pytest.mark.asyncio
async def test_quota_manager_rejects_invalid_limits_and_usage():
    with pytest.raises(ValueError, match="positive"):
        TenantQuotaManager(store=FakeQuotaStore(), rpm_limit=0)
    manager = TenantQuotaManager(store=FakeQuotaStore())
    with pytest.raises(ValueError, match="estimated_tokens"):
        await manager.consume_tokens("tenant-a", 0)
