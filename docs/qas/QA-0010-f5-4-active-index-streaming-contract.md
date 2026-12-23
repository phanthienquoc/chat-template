# QA-0010 — F5.4 query-side active index and true streaming contract
# QA-0010 — Contract active index phía query và streaming thực sự cho F5.4

- **Status / Trạng thái:** DECISIONS RECORDED — Implementer 2 may implement on isolated even-task branch; validation NOT RUN / DEFERRED / ĐÃ GHI QUYẾT ĐỊNH — Implementer 2 được triển khai trên branch task chẵn riêng; validation CHƯA CHẠY / HOÃN.
- **Date / Ngày:** 2026-12-22
- **Reviewed master:** `97c9e4be6a2ae04d8a23a65b74606ed84b00b4d6`
- **Source branch inspected:** `feat/rag-mvp-code-first` (diverged 72 ahead / 79 behind at initial compare; do not merge wholesale).
- **Target work branch:** `feat/rag-mvp-even-f5-4-query-sse` (created from PR #30 head; recheck PR #30 before pushing).

## 1. Evidence / Bằng chứng

The old mixed branch contains useful F5.4 source: query-api resolves active_index per tenant using `TenantConfigStore`, the PostgreSQL projection uses `rag_readonly` and transaction-local tenant RLS, and cache-key construction hashes the principal and includes tenant, ACL epoch and active index. It also contains tests for per-tenant index selection and index-switch cache separation.

However, its SSE endpoint first awaits the complete `service.query()` result and then emits the entire answer as one `delta`. `LlmProvider` exposes only `generate()`; OpenAI, Anthropic and Bedrock adapters have no incremental stream method. Therefore current SSE is not true streaming.

Nhánh cũ có code F5.4 hữu ích: query-api resolve active_index theo tenant qua `TenantConfigStore`; PostgreSQL projection dùng `rag_readonly` và tenant RLS theo transaction; cache key hash principal và gồm tenant, ACL epoch, active index. Có tests cho index theo tenant và cache tách khi đổi index.

Tuy nhiên SSE hiện chờ `service.query()` hoàn thành rồi mới phát toàn bộ answer thành một `delta`. `LlmProvider` chỉ có `generate()`; OpenAI, Anthropic và Bedrock chưa có stream incremental. Vì vậy SSE hiện tại chưa phải streaming thực sự.

## 2. Active-index decision / Quyết định active-index

- `DocumentRepository.set_active_index()` remains the sole write-side operation and source of truth for `tenants.active_index`, owned by Implementer 1 under F2.1.
- Keep `TenantConfigStore` as a **read-only query-side projection port**, not a second repository or a second source of truth. Its PostgreSQL adapter reads the same `tenants.active_index` row using `rag_readonly`, transaction-local `app.tenant_id`, and RLS. It must not write or create another table.
- Query-api production configuration must require this tenant config projection. Static `settings.active_index` fallback is test-only; missing tenant active index fails closed.
- Resolve active index on each request (or bounded cache with a correct invalidation/version contract); never use a process-global active index.
- Cache identity must include `tenant_id`, `principal_hash`, query/filters/top_k, tenant `acl_version`, and resolved `active_index`. Keep the existing SHA-256 principal hashing.

- `DocumentRepository.set_active_index()` là write-side duy nhất và nguồn chuẩn của `tenants.active_index`, thuộc Implementer 1 trong F2.1.
- Giữ `TenantConfigStore` là **read-only query-side projection port**, không phải repository thứ hai hay nguồn dữ liệu thứ hai. PostgreSQL adapter chỉ đọc cùng row `tenants.active_index` bằng `rag_readonly`, `app.tenant_id` transaction-local và RLS. Không được ghi hoặc tạo bảng khác.
- Production query-api phải yêu cầu projection này. Fallback `settings.active_index` chỉ dùng cho test; thiếu active index theo tenant phải fail-closed.
- Resolve active index theo từng request (hoặc bounded cache có contract invalidation/version đúng); không dùng active index toàn process.
- Cache key phải gồm `tenant_id`, `principal_hash`, query/filters/top_k, tenant `acl_version` và `active_index` đã resolve. Giữ principal hash SHA-256 hiện có.

## 3. Streaming port decision / Quyết định streaming port

Implementer 2 owns the F5.4 streaming path end-to-end. Extend `LlmProvider` additively; preserve `generate()` unchanged for non-streaming callers.

Recommended typed contract:
- `LlmStreamDelta(text: str)` for each ordered non-empty text delta.
- `LlmStreamFinal(model: str, input_tokens: int, output_tokens: int)` exactly once at successful end.
- `LlmProvider.stream(prompt, *, system_prompt, temperature, max_tokens) -> AsyncIterator[LlmStreamEvent]`, where `LlmStreamEvent = LlmStreamDelta | LlmStreamFinal`.
- Provider failure/cancellation raises the existing normalized provider exception/cancellation; never synthesize a final event or `done` on failure.
- Implement OpenAI, Anthropic and Bedrock adapters behind this port. Map HTTP 429/5xx, transport errors and Bedrock throttling/unavailability using existing provider error types. Close upstream response/stream on cancellation or client disconnect.
- Keep final usage/model metadata in the final event; do not concatenate all chunks before returning.

Implementer 2 sở hữu đường streaming F5.4 end-to-end. Mở rộng `LlmProvider` theo hướng additive; giữ nguyên `generate()` cho caller không streaming.

Contract typed đề xuất:
- `LlmStreamDelta(text: str)` cho từng text delta không rỗng, đúng thứ tự.
- `LlmStreamFinal(model: str, input_tokens: int, output_tokens: int)` đúng một lần khi kết thúc thành công.
- `LlmProvider.stream(prompt, *, system_prompt, temperature, max_tokens) -> AsyncIterator[LlmStreamEvent]`, với `LlmStreamEvent = LlmStreamDelta | LlmStreamFinal`.
- Provider lỗi/cancel phải raise provider exception/cancellation đã normalize; không giả lập final event hoặc `done` khi thất bại.
- Implement adapter OpenAI, Anthropic và Bedrock. Map HTTP 429/5xx, transport error, Bedrock throttling/unavailable bằng error type hiện có. Đóng upstream response/stream khi cancellation hoặc client disconnect.
- Giữ usage/model metadata ở final event; không gom toàn bộ chunk trước khi trả.

## 4. SSE contract / Contract SSE

1. Retrieve and complete authoritative ACL post-check before emitting any evidence/citations.
2. Emit `status` with retrieval/intent state.
3. Emit `citations` once, before generation deltas.
4. Emit zero or more ordered `delta` events as provider chunks arrive.
5. Emit exactly one `done` after successful final provider event; include index version and normalized usage/model metadata if the existing DTO allows it.
6. On provider failure, emit the established error event/HTTP path and no false `done`. On disconnect/cancellation, cancel and close upstream promptly.
7. Do not cache partial streams. Cache only a fully completed result after successful final event; cache read must be keyed by the complete identity in §2.

## 5. Ownership and files / Ownership và file

Implementer 2 owns:
- `packages/rag-contracts/rag_contracts/ports/interfaces.py` (additive streaming types/method only);
- provider LLM adapters under `packages/rag-clients/rag_clients/providers/`;
- `services/query-api/rag_query_api/service.py`, `app.py`, `main.py`;
- query/provider streaming unit and contract test source;
- ISSUE-0007 and ISSUE-0008.

Implementer 1 must not edit these F5.4 files while finishing F2.1 deletion adapter/production doc-service wiring. I2 must not edit F2.1 document repository, migrations or doc-service production files. No code from `feat/rag-mvp-code-first` may be merged wholesale; selectively reapply only reviewed F5.4-owned files and reconcile them with the shared contracts.

Implementer 2 sở hữu các file nêu trên. Implementer 1 không sửa file F5.4 trong lúc hoàn thiện F2.1. I2 không sửa repository/migration/doc-service production thuộc F2.1. Không merge toàn bộ `feat/rag-mvp-code-first`; chỉ reapply chọn lọc file F5.4 đã review và đồng bộ với contract chung.

## 6. Acceptance and validation / Nghiệm thu và validation

Author tests for tenant isolation, missing index fail-closed, cache invalidation on principal/ACL/index change, incremental ordered deltas, final usage event, provider errors, cancellation/client disconnect, and preservation of non-streaming generate. Tests/build/lint/type checks are **NOT RUN / DEFERRED** because no runnable environment exists. No migrations, CI, cloud or deployment actions.

Viết test source cho tenant isolation, thiếu index fail-closed, cache invalidation khi principal/ACL/index đổi, delta incremental đúng thứ tự, final usage event, provider errors, cancellation/client disconnect và backward compatibility của generate. Tests/build/lint/type checks **NOT RUN / DEFERRED** vì chưa có môi trường chạy. Không chạy migration, CI, cloud hay deployment.
