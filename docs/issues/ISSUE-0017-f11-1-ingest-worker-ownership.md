# ISSUE-0017 — F11.1 and ingest-worker source ownership
# ISSUE-0017 — Ownership source F11.1 và ingest-worker

- Status: DECIDED — implementation handoff pending
- Related: QA-0027, QA-0022, QA-0025, PR #52, #63, #64.

## Decision / Quyết định

I2 is the sole final owner of `services/ingest-worker/rag_ingest_worker/worker.py` and `tests/unit/test_ingest_worker.py` for F3.4/F2.2 composition. I1 extracts SQS/OpenTelemetry instrumentation into a reusable helper in an I1-owned non-worker path and removes direct changes to those two files from PR #52. I2 integrates the helper without changing business ordering.

I2 sở hữu cuối cùng hai file worker và test worker trong giai đoạn tích hợp F3.4/F2.2. I1 tách instrumentation thành helper riêng, xóa thay đổi trực tiếp hai file này khỏi #52; I2 tích hợp helper nhưng giữ nguyên thứ tự nghiệp vụ.

## Acceptance / Nghiệm thu

- No overlapping worker/test paths remain in #52.
- F3.4 ACK-last and F2.2 independent poller behavior remain intact.
- Trace propagation is preserved; instrumentation failure cannot change message lifecycle.
- Tests and runtime NOT RUN / DEFERRED.