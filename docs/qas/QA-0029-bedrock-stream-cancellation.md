# QA-0029 — Bedrock streaming cancellation and iterator ownership
# QA-0029 — Hủy luồng Bedrock và quyền sở hữu iterator

- Date / Ngày: 2026-12-23
- Status / Trạng thái: DECIDED — IMPLEMENTATION REQUIRED / ĐÃ QUYẾT ĐỊNH — CẦN TRIỂN KHAI
- Related: QA-0010, QA-0022, ISSUE-0019, PR #66.

## Evidence / Bằng chứng

The current Bedrock adapter advances a blocking event-stream iterator through repeated `asyncio.to_thread(next, iterator)` calls and closes the stream in `finally` using another thread. Cancelling the awaiting coroutine does not stop the underlying blocking thread. The cleanup can therefore close the same stream while an earlier `next()` remains in flight, and the cancelled `to_thread` wrapper may return control before that thread has terminated.

Adapter hiện tại gọi iterator blocking qua nhiều lần `asyncio.to_thread(next, iterator)` rồi đóng stream trong `finally` bằng thread khác. Hủy coroutine không dừng thread blocking; cleanup có thể đóng stream khi `next()` vẫn đang chạy, còn wrapper bị hủy có thể trả quyền điều khiển trước khi thread kết thúc.

## Decision / Quyết định

Use one dedicated single-owner blocking iterator pump for each Bedrock stream. Exactly one worker thread may call `next(iterator)`, sequentially. The async consumer receives events through a bounded handoff so backpressure is preserved. Do not submit overlapping `next()` calls.

On consumer cancellation, signal stop and invoke the stream transport's `close()` exactly once as the interrupt operation for the outstanding read. Await/shield the in-flight worker completion before propagating the original cancellation. Do not invoke a second close and do not suppress the original `CancelledError`. Cleanup exceptions may be recorded but must not replace cancellation. Normal completion also closes exactly once.

Mỗi Bedrock stream dùng một iterator pump blocking có single-owner. Chỉ một worker thread được gọi `next(iterator)`, tuần tự; async consumer nhận event qua handoff có giới hạn để giữ backpressure. Không submit nhiều lần `next()` đồng thời.

Khi consumer bị hủy, phát tín hiệu dừng và gọi `stream.close()` đúng một lần để ngắt lần đọc đang chờ; await/shield worker đang chạy kết thúc rồi mới truyền tiếp cancellation gốc. Không gọi close lần hai, không nuốt `CancelledError`. Lỗi cleanup không được thay thế cancellation. Khi kết thúc bình thường cũng chỉ close một lần.

If a supported botocore transport cannot interrupt a blocked read via close, configure and document a finite read timeout and guarantee bounded cancellation; never detach an unbounded worker thread. Do not claim immediate cancellation unless the transport contract supports it.

Nếu transport botocore được hỗ trợ không thể ngắt lần đọc blocking bằng close, phải cấu hình và ghi rõ read timeout hữu hạn để cancellation có giới hạn; tuyệt đối không bỏ lại worker thread không giới hạn. Không tuyên bố hủy tức thời nếu transport không hỗ trợ.

## Acceptance / Nghiệm thu

- One iterator owner; no concurrent `next()` calls.
- Exactly one close attempt on normal completion and cancellation.
- Cancellation closes the underlying response, waits for the outstanding read to terminate, and re-raises the original cancellation.
- Deterministic blocking-iterator tests prove close unblocks the read, no duplicate close/next overlap, backpressure and no leaked worker.
- Provider errors/cancellation never emit `LlmStreamFinal`; normal completion emits one final only after `messageStop`.
- Preserve SSE cancellation on client disconnect and do not cache incomplete/failed streams.

- Chỉ một iterator owner; không gọi `next()` đồng thời.
- Close đúng một lần khi hoàn tất bình thường hoặc cancellation.
- Cancellation đóng response, chờ lần đọc đang chạy kết thúc và truyền lại cancellation gốc.
- Có test blocking iterator xác định được close ngắt read, không close trùng/next chồng lấn, giữ backpressure và không rò worker.
- Provider error/cancellation không phát `LlmStreamFinal`; hoàn tất bình thường chỉ phát một final sau `messageStop`.
- Giữ cancellation khi client disconnect và không cache stream chưa hoàn tất/thất bại.

All tests and runtime validation remain **NOT RUN / DEFERRED**. / Mọi test và runtime validation vẫn **NOT RUN / DEFERRED**.
