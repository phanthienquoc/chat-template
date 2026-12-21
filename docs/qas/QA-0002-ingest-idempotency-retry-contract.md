# QA-0002 — Durable ingestion idempotency and SQS retry ownership

- **Status:** Awaiting Solution Architect decision
- **Owner:** Solution Architect
- **Raised by:** Implementer 1
- **Related:** Task 3.1, `packages/rag-core/rag_core/ingest/consumer.py`, `packages/rag-core/rag_core/ingest/state_machine.py`, `services/ingest-worker/rag_ingest_worker/main.py`, migration `001_initial_schema.sql`

## Context

The repository currently contains two ingestion execution paths:

- `IngestConsumer` implements idempotency claims, state transitions, retry publication and dead-letter publication, but its state store is currently in-memory in the available implementation/tests.
- The deployed `rag_ingest_worker.main` entrypoint constructs `IngestWorker`, which acknowledges successful jobs and leaves failed messages unacknowledged for SQS redrive, but does not use the idempotency state machine.

The existing `ingest_jobs` table has unique `idempotency_key`, `attempt`, `state` and `last_error`, but its migration currently grants the `rag_readonly` role SELECT only. The worker has no durable write-side state-store adapter.

## Questions for decision

### Q1 — Canonical retry owner

**VI:** Task 3.1 và thiết kế gốc yêu cầu retry/backoff/DLQ. Xin chốt chỉ dùng một cơ chế:
1. SQS native redrive + visibility timeout (worker không tự publish retry), hay
2. application-managed retry queue + DLQ (consumer tự publish retry và ack source), hay
3. kết hợp có phân vai rõ ràng?

Hiện worker entrypoint dùng phương án 1, còn `IngestConsumer` dùng phương án 2. Không nên vận hành đồng thời hai retry controller cho cùng một job.

**EN:** Task 3.1 requires retry/backoff/DLQ. Please select one canonical mechanism: (1) SQS native redrive + visibility timeout, (2) application-managed retry queue + DLQ, or (3) a clearly partitioned hybrid. The current entrypoint uses (1), while `IngestConsumer` uses (2). Two retry controllers should not independently manage the same job.

### Q2 — Durable idempotency store and DB permissions

**VI:** Có chấp thuận dùng `ingest_jobs` làm durable idempotency/state store không? Nếu có, xin xác nhận worker được dùng DB role riêng có quyền tối thiểu nào (INSERT/UPDATE/SELECT trên `ingest_jobs`; có cần tenant RLS với `SET LOCAL app.tenant_id` không). Migration hiện chỉ GRANT SELECT cho `rag_readonly`.

**EN:** Is `ingest_jobs` approved as the durable idempotency/state store? If so, what minimum permissions should a dedicated worker DB role receive (INSERT/UPDATE/SELECT on `ingest_jobs`), and must it use tenant RLS with `SET LOCAL app.tenant_id`? The current migration grants SELECT only to `rag_readonly`.

### Q3 — Claim/lease and crash recovery semantics

**VI:** Khi worker claim job rồi crash trước khi ack, claim có lease/expiry để message được xử lý lại không? Xin chốt các trạng thái terminal, cách reclaim lease hết hạn, và quy tắc xử lý delivery có attempt thấp hơn DB attempt. Đặc biệt, không được ack duplicate nếu DB chưa xác nhận job đã INDEXED/FAILED terminal.

**EN:** If a worker crashes after claiming a job but before acknowledging SQS, should the claim have a lease/expiry so the job can be reclaimed? Please define terminal states, expired-lease recovery and handling of deliveries whose attempt is lower than the DB attempt. A duplicate must not be acknowledged unless the database confirms the job is terminal (INDEXED/FAILED).

### Q4 — Visibility timeout and long-running jobs

**VI:** Ingestion/OCR/embedding có thể vượt visibility timeout hiện tại 60 giây. Có yêu cầu heartbeat `ChangeMessageVisibility` theo chu kỳ, timeout tối đa, và shutdown graceful để không mất receipt handle không?

**EN:** Ingestion/OCR/embedding may exceed the current 60-second visibility timeout. Is periodic `ChangeMessageVisibility` heartbeat required, with a maximum extension policy and graceful shutdown handling for in-flight receipt handles?

## Safe implementation defaults pending decision

- Do not wire the in-memory state store into the production entrypoint.
- Do not run both application retry publication and SQS native redrive for the same message.
- Keep deterministic vector IDs/upserts so reprocessing the same document version remains idempotent at the vector layer.
- Acknowledge a duplicate only after durable state confirms a terminal outcome.
- Do not loosen read-only SQL permissions; use a dedicated least-privilege worker role if write access is approved.

## Solution Architect response / decision log

_Add decisions here with date, rationale, and schema/permission changes. / Ghi quyết định tại đây kèm ngày, lý do và thay đổi schema/quyền._
