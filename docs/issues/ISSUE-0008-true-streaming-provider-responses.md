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
