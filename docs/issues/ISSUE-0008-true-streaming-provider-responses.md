# ISSUE-0008 — LLM response streaming is not yet incremental

- **Status:** Open
- **Severity:** Medium
- **Affected area:** F5 query-api SSE and provider adapters

## Observation

The query API exposes SSE events, but the current implementation generates the complete answer before emitting a single `delta` event. It does not yet stream provider tokens/chunks incrementally.

## Required work

1. Add a streaming method to the LLM provider port.
2. Implement OpenAI, Anthropic and Bedrock streaming adapters with normalized usage and error handling.
3. Preserve the grounded prompt, untrusted-source boundaries and final citation event.
4. Add tests for chunk ordering, cancellation, upstream errors and final `done` event.


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Trung bình.
- **Phạm vi ảnh hưởng:** SSE query-api và provider adapters.

### Hiện trạng
Query API có SSE endpoint nhưng hiện tại chỉ tạo xong toàn bộ câu trả lời rồi phát một event `delta`. Chưa stream token/chunk liên tục từ provider.

### Công việc cần làm
1. Thêm streaming method vào LLM provider port.
2. Viết streaming adapter cho OpenAI, Anthropic và Bedrock, chuẩn hóa usage và lỗi.
3. Giữ nguyên grounded prompt, ranh giới dữ liệu nguồn không tin cậy và citation event cuối.
4. Test thứ tự chunk, cancellation, lỗi upstream và event `done` cuối cùng.
