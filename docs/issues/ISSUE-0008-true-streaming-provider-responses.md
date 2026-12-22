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

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §7.

- **Implementer 1 owns F5.3 (odd task).** Extend the LLM port additively with an async stream method that yields text chunks and a terminal model/usage result; preserve generate() for callers not migrated yet.
- Implement OpenAI, Anthropic and Bedrock stream adapters behind the same port. Normalize cancellation and provider errors using existing error types.
- Query SSE order: status → citations → zero or more incremental delta events → exactly one done. On upstream failure/cancellation, emit the defined error path and never emit a false done.
- The existing non-streaming path is not a blocker for other query work. Tests remain authored/deferred; do not run them in this session.


## Task mapping correction — F5.4 / Đính chính task — F5.4

The approved plan §2.2 defines F5.3 as rerank + grounded prompt + generate + citations (odd task, Implementer 1) and F5.4 as SSE `/v1/query` + cache key (even task, Implementer 2). Therefore the incremental SSE/provider streaming work in this issue belongs to **Implementer 2 under F5.4**, not F5.3/Implementer 1. This section supersedes the earlier ownership sentence above.

Plan §2.2 quy định F5.3 là rerank + grounded prompt + generate + citation (task lẻ, Implementer 1), còn F5.4 là SSE `/v1/query` + cache key (task chẵn, Implementer 2). Vì vậy incremental SSE/provider streaming trong issue này thuộc **Implementer 2 theo F5.4**, không thuộc F5.3/Implementer 1. Phần này thay thế câu phân công cũ ở trên.

Implementer 2 must preserve the existing non-streaming `generate()` API and add a compatible incremental stream path for providers used by F5.4. Keep grounded prompt/untrusted-data boundaries and citations intact. SSE sequence must emit status, citation metadata, zero or more ordered deltas, then exactly one done on success; on upstream failure/cancellation, use the defined error path and never emit a false done. Cache keys must include principal_hash, tenant acl_version and tenant active_index. Implement test source, but do not execute it.

Implementer 2 giữ API `generate()` hiện có và bổ sung đường stream incremental tương thích cho provider dùng trong F5.4. Giữ grounded prompt, ranh giới untrusted data và citation. SSE phải có status, citation metadata, các delta đúng thứ tự, rồi đúng một done khi thành công; nếu upstream lỗi/cancel thì dùng error path, không phát done giả. Cache key gồm principal_hash, tenant acl_version và active_index theo tenant. Chỉ viết test source, không chạy test.

No runnable environment is currently available; all tests and validation remain **NOT RUN / DEFERRED**. See [QA-0008](../qas/QA-0008-code-only-implementation-coordination.md).


## SA task allocation — F5.4 / Phân công SA — F5.4

Incremental provider streaming and SSE `/v1/query` are owned by Implementer 2 under F5.4, not Implementer 1/F5.3. I2's isolated work branch is `feat/rag-mvp-even-f5-4-query-sse`, based on PR #30 head `82ee291435566d50e9242fcddcc59d246ce462e9`. Keep changes to query-api orchestration/streaming and its tests; do not edit F2.1 repository adapter paths.

Preserve the approved event sequence/types `status`, `citations`, incremental `delta`, `done`; propagate cancellation and provider errors; do not buffer a completed response and label it streaming. Keep existing non-streaming `generate()` compatibility. Author tests only; validation **NOT RUN / DEFERRED**.


## QA-0010 decision — incremental provider stream / Quyết định QA-0010 — stream provider incremental

Source review confirmed the existing SSE endpoint waits for the full query result and emits the complete answer as one `delta`; the provider port/adapters expose only `generate()`. Implementer 2 owns F5.4 and must add a typed async stream path (`LlmStreamDelta` followed by exactly one `LlmStreamFinal` on success) while preserving `generate()`. Implement OpenAI, Anthropic and Bedrock adapters, normalize existing provider errors, close upstream on cancellation/disconnect, emit ordered SSE deltas as chunks arrive, and never emit `done` on failure. Cache only completed results. Exact contract and ownership are in [QA-0010](../qas/QA-0010-f5-4-active-index-streaming-contract.md).


## Implementer 2 progress — 2026-12-22 / Tiến độ Implementer 2 — 2026-12-22

- F5.4 implementation is in isolated branch feat/rag-mvp-even-f5-4-query-sse-fresh (based on current master at branch creation).
- Added typed LlmStreamDelta / LlmStreamFinal and additive LlmProvider.stream() while preserving generate().
- Added OpenAI, Anthropic and Bedrock incremental adapters, including completion-marker checks and upstream close on cancellation.
- Query orchestration now emits status/citations before incremental deltas, emits one done only after a successful final provider event, and writes cache only after completion.
- Added tenant-aware active-index read projection with transaction-local RLS, query cache separation by resolved index, and quota wrapper support for streaming.
- Added authored tests for provider chunk order/usage, upstream cancellation, tenant index fail-closed/cache separation, SSE ordering/error behavior and quota enforcement.
- Tests/build/lint/type checks remain NOT RUN / DEFERRED. No runnable environment is available.


## Streaming quota error regression — 2026-12-22 / Hồi quy lỗi quota trong SSE — 2026-12-22

- Source review found that the lazy streaming quota wrapper can raise HTTP 429 after StreamingResponse has committed HTTP 200. The previous generic exception handler converted this to `query_failed`, dropping the quota classification and Retry-After hint.
- The F5.4 branch now maps streaming HTTP 429 to a bounded `quota_exceeded` SSE error with a numeric `retry_after`; other HTTP exceptions map to generic `request_rejected` without exposing internal detail.
- Added regression test source in `tests/unit/test_query_api.py` asserting quota error mapping, retry hint and no false `done`.
- Validation remains **NOT RUN / DEFERRED**. Intended command: `uv run pytest tests/unit/test_query_api.py`.

- Rà soát source phát hiện quota wrapper chạy lazy trong stream có thể raise HTTP 429 sau khi StreamingResponse đã commit HTTP 200. Handler generic trước đây chuyển lỗi này thành `query_failed`, làm mất phân loại quota và Retry-After.
- Branch F5.4 đã map HTTP 429 trong streaming thành SSE `quota_exceeded` có `retry_after` dạng số; HTTP exception khác thành `request_rejected` chung, không lộ chi tiết nội bộ.
- Đã bổ sung test source trong `tests/unit/test_query_api.py` kiểm tra mapping quota, retry hint và không phát `done` giả.
- Validation vẫn **NOT RUN / DEFERRED**. Lệnh dự kiến: `uv run pytest tests/unit/test_query_api.py`.
