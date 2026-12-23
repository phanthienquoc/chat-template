"""Tenant-scoped request, token and OCR page quotas."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol


@dataclass(frozen=True, slots=True)
class QuotaUsage:
    used: int
    allowed: bool
    retry_after_seconds: int
    already_consumed: bool = False


@dataclass(frozen=True, slots=True)
class OcrPageReservation:
    quota_key: str
    idempotency_key: str
    pages: int
    already_consumed: bool = False


class QuotaStore(Protocol):
    async def consume(
        self,
        key: str,
        amount: int,
        *,
        limit: int,
        ttl_seconds: int,
        idempotency_key: str | None = None,
    ) -> QuotaUsage: ...

    async def release(self, key: str, idempotency_key: str) -> None: ...


class TenantQuotaExceeded(RuntimeError):
    def __init__(self, resource: str, limit: int, retry_after_seconds: int) -> None:
        self.resource = resource
        self.limit = limit
        self.retry_after_seconds = max(1, retry_after_seconds)
        super().__init__(f"tenant quota exceeded for {resource} (limit={limit})")


class TenantQuotaManager:
    """Fixed-window RPM/TPM quotas and idempotent calendar-month OCR reservations."""

    def __init__(
        self,
        *,
        store: QuotaStore,
        rpm_limit: int = 60,
        tpm_limit: int = 60_000,
        ocr_pages_monthly_limit: int = 5_000,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if rpm_limit < 1 or tpm_limit < 1 or ocr_pages_monthly_limit < 1:
            raise ValueError("tenant quota limits must be positive")
        self.store = store
        self.rpm_limit = rpm_limit
        self.tpm_limit = tpm_limit
        self.ocr_pages_monthly_limit = ocr_pages_monthly_limit
        self.clock = clock

    @staticmethod
    def _tenant_key(tenant_id: str) -> str:
        if not tenant_id:
            raise ValueError("tenant_id is required for quota accounting")
        return hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()[:24]

    async def _consume(
        self,
        *,
        key: str,
        amount: int,
        limit: int,
        ttl_seconds: int,
        resource: str,
        idempotency_key: str | None = None,
        retry_after_seconds: int | None = None,
    ) -> QuotaUsage:
        usage = await self.store.consume(
            key,
            amount,
            limit=limit,
            ttl_seconds=ttl_seconds,
            idempotency_key=idempotency_key,
        )
        if not usage.allowed:
            raise TenantQuotaExceeded(
                resource,
                limit,
                retry_after_seconds or usage.retry_after_seconds,
            )
        return usage

    async def consume_request(self, tenant_id: str) -> QuotaUsage:
        now = self.clock()
        minute = int(now) // 60
        retry_after = 60 - (int(now) % 60)
        return await self._consume(
            key=f"quota:rpm:{self._tenant_key(tenant_id)}:{minute}",
            amount=1,
            limit=self.rpm_limit,
            ttl_seconds=120,
            resource="requests_per_minute",
            retry_after_seconds=retry_after,
        )

    async def consume_tokens(self, tenant_id: str, estimated_tokens: int) -> QuotaUsage:
        if not 1 <= estimated_tokens <= 2_000_000:
            raise ValueError("estimated_tokens must be between 1 and 2000000")
        now = self.clock()
        minute = int(now) // 60
        retry_after = 60 - (int(now) % 60)
        return await self._consume(
            key=f"quota:tpm:{self._tenant_key(tenant_id)}:{minute}",
            amount=estimated_tokens,
            limit=self.tpm_limit,
            ttl_seconds=120,
            resource="tokens_per_minute",
            retry_after_seconds=retry_after,
        )

    async def reserve_ocr_pages(
        self,
        tenant_id: str,
        pages: int,
        *,
        idempotency_key: str,
    ) -> OcrPageReservation:
        if not 1 <= pages <= 100_000:
            raise ValueError("OCR pages must be between 1 and 100000")
        if not idempotency_key:
            raise ValueError("OCR quota idempotency_key is required")
        now = datetime.now(timezone.utc)
        if now.month == 12:
            next_month = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
        else:
            next_month = datetime(now.year, now.month + 1, 1, tzinfo=timezone.utc)
        retry_after = max(1, int((next_month - now).total_seconds()))
        ttl_seconds = retry_after + 3600
        tenant_hash = self._tenant_key(tenant_id)
        month = now.strftime("%Y%m")
        quota_key = f"quota:ocr-pages:{tenant_hash}:{month}"
        idem_hash = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        redis_idem_key = f"quota:ocr-pages:idem:{tenant_hash}:{month}:{idem_hash}"
        usage = await self._consume(
            key=quota_key,
            amount=pages,
            limit=self.ocr_pages_monthly_limit,
            ttl_seconds=ttl_seconds,
            resource="ocr_pages_per_month",
            idempotency_key=redis_idem_key,
            retry_after_seconds=retry_after,
        )
        return OcrPageReservation(
            quota_key=quota_key,
            idempotency_key=redis_idem_key,
            pages=pages,
            already_consumed=usage.already_consumed,
        )

    async def release_ocr_pages(self, reservation: OcrPageReservation) -> None:
        await self.store.release(reservation.quota_key, reservation.idempotency_key)
