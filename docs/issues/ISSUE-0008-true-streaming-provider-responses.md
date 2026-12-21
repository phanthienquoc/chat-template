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
