# ISSUE-0017 — Overlapping F11.1 and ingest-worker source ownership
# ISSUE-0017 — Xung đột ownership source giữa F11.1 và ingest-worker

- Status: Open — awaiting SA file-boundary decision
- Severity: Medium / integration blocker
- Affected tasks: F11.1, F3.4, F2.2
- Related: QA-0022, QA-0025, QA-0027, PR #52, PR #61, PR #62

## Observation / Quan sát

PR #52 (I1 F11.1) changes `services/ingest-worker/rag_ingest_worker/worker.py` and `tests/unit/test_ingest_worker.py` for SQS/OpenTelemetry instrumentation.

PR #61 (I2 F3.4), stacked on shared storage PR #55, changes the same worker module/test paths for exact version identity, atomic manifest completion, prior-version exact-ID cleanup and ACK-last ordering. PR #62 (I2 F2.2) continues the worker-owned ACL consumer path on that stack.

QA-0022 assigns F11.1 to I1 and F3.4/F2.2 worker integration to I2, but no explicit final composition owner exists for the overlapping paths.

## Impact / Ảnh hưởng

Independent whole-file refreshes may drop OTel SQS spans or regress durable ingest/ACL worker behavior. PR merge order is unsafe until the source boundary is explicit.

## Attempted approaches / Hướng đã thử

- Reviewed QA-0022, QA-0025, current task ledger and PR changed-path summaries.
- Confirmed overlap on the exact worker source and test paths.
- No edits, cherry-picks, rebases or overwrites were attempted on either worker path.

## Next action / Hành động tiếp theo

SA must select a non-overlapping tracing wrapper boundary or designate one final worker-file composition owner and handoff order. See bilingual QA-0027. Both PRs remain Draft/unmerged until resolved.

## Validation / Kiểm chứng

Tests and runtime checks NOT RUN / DEFERRED. No CI, deployment, migration or cloud operation.
