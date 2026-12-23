# QA-0027 — F11.1 SQS instrumentation and ingest-worker ownership
# QA-0027 — Instrumentation SQS F11.1 và ownership ingest-worker

- Date / Ngày: 2026-12-22
- Status / Trạng thái: DECIDED — IMPLEMENTATION REQUIRED / ĐÃ QUYẾT ĐỊNH — CẦN TRIỂN KHAI
- Related: QA-0022, QA-0025, ISSUE-0017, PR #52, #63, #64.

## Decision / Quyết định

**I2 owns the final composition of** `services/ingest-worker/rag_ingest_worker/worker.py` and `tests/unit/test_ingest_worker.py` for the current integration window. This includes F3.4 completion/cleanup/ACK ordering and F2.2 ACL consumer lifecycle.

**I1 owns reusable F11.1 instrumentation outside those two paths.** Extract SQS tracing into a small helper/wrapper under an I1-owned non-worker path, with its own unit tests. The helper preserves W3C trace context but does not own worker scheduling, acknowledgement, retry or business ordering.

I2 integrates the helper at final worker composition points without changing F3.4/F2.2 ordering. I1 removes direct edits to the two I2-owned worker paths from PR #52 after preserving equivalent behavior in the helper. Do not cherry-pick whole-file snapshots or overwrite I2 files.

## Acceptance / Nghiệm thu

- Exactly one owner (I2) for worker.py and test_ingest_worker.py during this integration.
- I1 helper tests cover propagation/instrumentation and failure transparency; no worker test file changes by I1.
- I2 tests retain vector upsert → complete_ingest → exact-ID cleanup → ACK-last and independent ACL poller lifecycle.
- Tracing failures must not alter SQS business semantics or cause duplicate acknowledgement.
- Both PRs remain Draft until source review. Tests/runtime remain NOT RUN / DEFERRED.

## Handoff / Bàn giao

I1 publishes helper API and path list on #52, then removes worker.py/test_ingest_worker.py changes from that PR. I2 consumes the helper on #63/#64 and keeps final composition. No merge, force-push or whole-file overwrite.