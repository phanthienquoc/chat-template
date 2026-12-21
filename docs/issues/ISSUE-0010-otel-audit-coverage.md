# ISSUE-0010 — OpenTelemetry SDK/exporter and complete audit coverage

- **Status:** Open — task 11.1 partial
- **Affected task:** 11.1 — OTel trace request_id across services + audit log
- **Repository:** `phanthienquoc/chat-template`
- **Date:** 2026-12-22

## Evidence

Implemented request-scoped context, W3C `traceparent` validation/propagation, HTTPX propagation, ASGI response headers and structured audit events in `packages/rag-core/rag_core/observability.py`. Middleware is wired into doc-service, query-api and MCP hosts. Query API emits audit events for successful queries.

The current implementation does not yet create OpenTelemetry SDK spans or configure an exporter. Audit calls are not yet integrated for every MCP tool, document/ACL mutation, and SQL execution path.

## Impact

Request/trace identifiers can cross the currently wired ASGI/HTTPX boundaries, and successful query activity is auditable. However, distributed span visualization and complete audit coverage required by architecture §9.4 are not accepted.

## Attempted approach

Kept the initial implementation framework-neutral and used W3C Trace Context to avoid introducing an unverified exporter/backend configuration. Added unit tests for header validation, context lifecycle, downstream propagation and audit payload safety. Tests remain NOT RUN / DEFERRED.

## Next action

Add the approved OpenTelemetry SDK/instrumentation/exporter dependencies and service resource configuration, then create spans around inbound requests and outbound provider calls. Integrate audit emission at MCP tool, document/ACL mutation and SQL execution boundaries. Add tests and validate after the user-authorized test phase.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §7.

- **Implementer 1 owns F11.1.** Add the OpenTelemetry SDK/provider/exporter and instrument inbound ASGI requests plus outbound HTTP/provider calls, continuing the validated W3C trace context already propagated by middleware.
- Add service.name/service.version/deployment.environment resource attributes; preserve the same trace_id across services.
- Complete audit emission at MCP tool execution, document/ACL mutations and SQL execution. Record actor/tenant/action/target/status/request_id/trace_id and a one-way SQL fingerprint only; never log raw SQL, prompts, content, tokens or secrets.
- Current W3C context/audit helper is useful partial implementation, not full acceptance. Tests remain NOT RUN / DEFERRED.
