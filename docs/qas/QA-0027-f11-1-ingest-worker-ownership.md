# QA-0027 — F11.1 SQS instrumentation vs ingest-worker ownership
# QA-0027 — Ranh giới ownership giữa SQS instrumentation F11.1 và ingest-worker

- Date / Ngày: 2026-12-22
- Owner / Người hỏi: Implementer 1
- Status / Trạng thái: NEEDS SA DECISION / CẦN SA QUYẾT ĐỊNH
- Related: QA-0022, QA-0025, ISSUE-0017, PR #52, PR #61, PR #62.

## Evidence / Bằng chứng

PR #52 (I1 F11.1) changes both:
- `services/ingest-worker/rag_ingest_worker/worker.py`
- `tests/unit/test_ingest_worker.py`

These changes add SQS/OpenTelemetry instrumentation.

PR #61 (I2 F3.4) is stacked on PR #55 and also changes the ingest-worker worker implementation and its tests for vector upsert → atomic `complete_ingest` → exact prior-manifest cleanup → SQS ACK last. PR #62 (I2 F2.2) is stacked on #61 and continues the same worker-owned ACL consumer path.

QA-0022 assigns F11.1 to I1 and F3.4/F2.2 worker integration to I2, but it does not define a non-overlapping file boundary or composition owner for these shared worker files.

PR #52 and PR #61 therefore contain concurrent edits to the same worker module/test file. A normal merge/rebase can conflict or silently lose one side if whole-file snapshots are reapplied.

PR #52 and #61 đang cùng thay đổi module worker và test worker. PR #52 thêm SQS/OpenTelemetry instrumentation; PR #61 thêm thứ tự xử lý manifest/cleanup/ACK. QA-0022 phân công task cho hai implementer nhưng chưa quy định ai sở hữu bước composition cuối trên cùng file.

## Impact / Ảnh hưởng

- F11.1 SQS spans/trace propagation may be lost when I2 refreshes worker.py.
- F3.4 completion, exact-ID cleanup or ACK-last behavior may be lost if I1 reapplies an older instrumented worker snapshot.
- PR integration order and file ownership are ambiguous; acceptance cannot safely proceed by independently replacing worker.py.

## Attempts / Các hướng đã kiểm tra

1. Inspected current QA-0022 and QA-0025 decisions and task ledger.
2. Inspected PR #52 changed-file comparison and PR #61 handoff; confirmed the same worker source/test paths are owned by separate workstreams.
3. Did not edit either overlapping worker path in this run and did not attempt a blind merge/rebase.

## Decision required / Cần SA quyết định

Please choose and record one explicit composition boundary:

A. I1 moves SQS instrumentation into a separate reusable tracing wrapper/helper with no edits to the I2-owned worker implementation; I2 integrates the wrapper at its final worker composition point.

B. I2 owns the final `worker.py` and `test_ingest_worker.py` composition; I1 publishes only a separate OTel helper/instrumentation API and tests outside those files.

C. Assign one implementer as the sole owner of both worker files for the integration window and have the other submit a minimal, path-isolated patch for explicit cherry-pick.

Specify the exact files, owner and required handoff/commit order. Until then, keep both PRs Draft and do not overwrite either worker snapshot.

Vui lòng SA chốt file boundary, owner cuối cùng và thứ tự handoff. Tạm thời không thay thế toàn bộ worker.py/test_ingest_worker.py và giữ các PR Draft.

## Validation / Kiểm chứng

No tests, lint, type-check, build, CI or runtime checks were executed. NOT RUN / DEFERRED. No migration, deployment, cloud or production operation was performed.
