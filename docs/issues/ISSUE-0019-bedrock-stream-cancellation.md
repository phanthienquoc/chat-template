# ISSUE-0019 — Bedrock stream cancellation race
# ISSUE-0019 — Race khi hủy Bedrock stream

- Status: DECIDED — implementation required
- Related: QA-0029, QA-0010, PR #66.

## Problem / Vấn đề

The Bedrock adapter uses blocking `next(iterator)` in `asyncio.to_thread`. Cancelling the async task does not stop the underlying thread; current cleanup may call `stream.close()` concurrently while that read remains active and may leave the worker thread detached.

Adapter Bedrock gọi `next(iterator)` blocking trong `asyncio.to_thread`. Hủy async task không dừng thread; cleanup hiện tại có thể gọi `stream.close()` đồng thời với lần read còn chạy và có thể để worker thread bị tách khỏi lifecycle.

## Resolution / Hướng xử lý

Implement QA-0029: one dedicated single-owner iterator pump, bounded async handoff, exactly one close on cancellation/completion, close used as the transport interrupt for the outstanding read, and await/shield the in-flight read before propagating the original cancellation. If close cannot interrupt the supported transport, use a finite documented read timeout; never leave an unbounded detached thread. Add deterministic blocking iterator cancellation/close tests. No tests are to be executed in the current no-runtime phase.

Triển khai QA-0029: một iterator pump single-owner, handoff async có giới hạn, close đúng một lần khi cancellation/hoàn tất, dùng close làm thao tác ngắt read đang chờ và await/shield read đó trước khi truyền cancellation gốc. Nếu close không ngắt được transport hỗ trợ, dùng read timeout hữu hạn được ghi rõ; không để thread detached vô hạn. Bổ sung test blocking iterator cho cancellation/close. Giai đoạn hiện tại không chạy test.

## Acceptance / Nghiệm thu

See QA-0029. All tests, lint, type checks, build, CI and runtime remain NOT RUN / DEFERRED.
