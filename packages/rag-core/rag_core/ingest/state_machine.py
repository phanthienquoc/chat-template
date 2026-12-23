from __future__ import annotations

from typing import Protocol

from rag_contracts.events import IngestStatus


class InvalidIngestTransition(ValueError):
    pass


class IngestStateMachine:
    _transitions = {
        IngestStatus.UPLOADED: frozenset({IngestStatus.QUEUED}),
        IngestStatus.QUEUED: frozenset(
            {IngestStatus.PARSING, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}
        ),
        IngestStatus.PARSING: frozenset(
            {IngestStatus.CHUNKING, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}
        ),
        IngestStatus.CHUNKING: frozenset(
            {IngestStatus.EMBEDDING, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}
        ),
        IngestStatus.EMBEDDING: frozenset(
            {IngestStatus.INDEXED, IngestStatus.RETRY_SCHEDULED, IngestStatus.FAILED}
        ),
        IngestStatus.RETRY_SCHEDULED: frozenset(
            {IngestStatus.PARSING, IngestStatus.FAILED}
        ),
        IngestStatus.INDEXED: frozenset(),
        IngestStatus.FAILED: frozenset(),
        IngestStatus.DELETING: frozenset({IngestStatus.DELETED}),
        IngestStatus.DELETED: frozenset(),
    }

    @classmethod
    def validate(
        cls, current: IngestStatus | None, target: IngestStatus
    ) -> None:
        if current is None:
            if target is not IngestStatus.QUEUED:
                raise InvalidIngestTransition(
                    f"Initial ingest status must be QUEUED, got {target.value}"
                )
            return
        if target not in cls._transitions[current]:
            raise InvalidIngestTransition(
                f"Cannot transition ingest status from {current.value} to {target.value}"
            )


class IngestStateStore(Protocol):
    async def claim(self, idempotency_key: str, attempt: int) -> bool: ...

    async def transition(
        self, idempotency_key: str, status: IngestStatus, *, error: str | None = None
    ) -> None: ...

    async def schedule_retry(self, idempotency_key: str, next_attempt: int) -> None: ...

    async def complete(self, idempotency_key: str) -> None: ...

    async def release(self, idempotency_key: str) -> None: ...


class InMemoryIngestStateStore:
    def __init__(self) -> None:
        self.statuses: dict[str, IngestStatus] = {}
        self.errors: dict[str, str] = {}
        self.highest_attempts: dict[str, int] = {}
        self._active: set[str] = set()
        self._completed: set[str] = set()

    async def claim(self, idempotency_key: str, attempt: int) -> bool:
        if attempt < 1:
            raise ValueError("attempt must be positive")
        if idempotency_key in self._completed or idempotency_key in self._active:
            return False
        highest_attempt = self.highest_attempts.get(idempotency_key, 0)
        if attempt < highest_attempt:
            return False
        self.highest_attempts[idempotency_key] = attempt
        self._active.add(idempotency_key)
        if idempotency_key not in self.statuses:
            self.statuses[idempotency_key] = IngestStatus.QUEUED
        return True

    async def transition(
        self, idempotency_key: str, status: IngestStatus, *, error: str | None = None
    ) -> None:
        if idempotency_key not in self._active:
            raise RuntimeError("ingest job must be claimed before changing state")
        current = self.statuses.get(idempotency_key)
        IngestStateMachine.validate(current, status)
        self.statuses[idempotency_key] = status
        if error is not None:
            self.errors[idempotency_key] = error
        elif status is IngestStatus.INDEXED:
            self.errors.pop(idempotency_key, None)

    async def schedule_retry(self, idempotency_key: str, next_attempt: int) -> None:
        if idempotency_key not in self._active:
            raise RuntimeError("ingest job must be claimed before scheduling retry")
        current_attempt = self.highest_attempts.get(idempotency_key, 0)
        if next_attempt != current_attempt + 1:
            raise ValueError("next_attempt must increment the current attempt by one")
        if self.statuses.get(idempotency_key) is not IngestStatus.RETRY_SCHEDULED:
            raise RuntimeError("job must enter RETRY_SCHEDULED before retry is released")
        self.highest_attempts[idempotency_key] = next_attempt
        self._active.remove(idempotency_key)

    async def complete(self, idempotency_key: str) -> None:
        if idempotency_key not in self._active:
            raise RuntimeError("ingest job must be claimed before completion")
        self._active.remove(idempotency_key)
        self._completed.add(idempotency_key)

    async def release(self, idempotency_key: str) -> None:
        self._active.discard(idempotency_key)
