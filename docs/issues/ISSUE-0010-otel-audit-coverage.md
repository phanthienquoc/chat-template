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


## Implementer 1 source update — 2026-12-22 / Cập nhật source Implementer 1 — 2026-12-22

Implemented the SDK/exporter and audit boundaries as source on branch \`feat/rag-mvp-implementer-1-f11-1-otel-sdk-audit\`:

- Added OpenTelemetry API/SDK, OTLP HTTP trace exporter and HTTPX instrumentation dependencies to \`rag-core\`.
- Added process-level TracerProvider with service.name, service.version and deployment.environment resource attributes; OTLP endpoint and headers are environment-configurable. HTTPX client spans sanitize URL query/fragment data and propagate W3C trace context.
- Upgraded the existing ASGI request middleware to create server spans from a validated incoming traceparent, emit a child traceparent downstream, record HTTP status/exception and preserve request_id/trace_id.
- Authenticated tenant dependency now exposes the verified TenantContext to request scope for audit only; tenant identity is still derived from verified JWT.
- Added document upload creation/completion and ACL mutation audit events with actor, action, target, outcome and HTTP status.
- Added MCP backend decorator audit events for all seven backend methods; arguments, prompts and document content are not recorded.
- Added SQL execution audit at the PostgreSQL adapter using SHA-256 fingerprint and dataset target IDs only; raw SQL is never logged.
- Added SQS consumer spans around ingestion processing.
- Added regression test source for W3C child-span propagation, service resource attributes, document audit, MCP audit success/failure, SQL fingerprint redaction and worker span context.

**Configuration boundary:** when neither \`OTEL_EXPORTER_OTLP_TRACES_ENDPOINT\` nor \`OTEL_EXPORTER_OTLP_ENDPOINT\` is configured, SDK spans are created but not exported. A local/staging collector endpoint and credentials (if required) must be supplied through deployment configuration; no collector or cloud resource was provisioned in this run.

**Tests NOT RUN / DEFERRED.** Exact later commands:

\`\`\`bash
uv run pytest tests/unit/test_observability.py
uv run pytest tests/unit/test_postgres_sql_store.py
uv run pytest tests/unit/test_ingest_worker.py
uv run pytest services/mcp-server/tests/test_audit_backend.py
uv run pytest
\`\`\`

No runtime verification, CI, migration, build, deployment or cloud operation was performed. F11.1 remains implementation-in-progress until source review, exporter configuration and runtime validation are available.


### Remaining acceptance gaps / Khoảng trống nghiệm thu còn lại

- Boto3/Botocore calls (including Bedrock Runtime, S3, SQS and Textract) are not instrumented in this slice. HTTPX-based provider calls are traced. The official Botocore instrumentation includes a Bedrock Runtime extension; review its emitted GenAI attributes/events for prompt/completion leakage and obtain an approved redaction strategy before enabling it. Reference: https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/botocore/botocore.html
- Deletion lifecycle audit at the durable repository boundary remains pending the F2.1/F2.3 merge/reconciliation; the current ASGI audit covers upload create/complete and ACL update.
- The OTLP exporter is active only when a traces endpoint is configured. No collector endpoint/credentials are available in this no-runtime phase.
- Runtime verification, exporter delivery, service resource identity per deployment, and full cross-service trace continuity remain NOT RUN / DEFERRED.


## F7.3 + F11.1 same-file integration — PR #44 / Tích hợp auth F7.3 + audit F11.1 — PR #44

The integrated MCP entrypoint retains the F11.1 AuditedMcpBackend wrapper and composes it with the F7.3 Client Credentials token provider, RS256 identity assertion signer and downstream-auth app state. The query-api dual-credential dependency now writes the successfully verified TenantContext to request.state, preserving the audit middleware's verified actor/tenant context. No user token, prompt, content, secret or raw SQL is added to audit payloads.

Botocore instrumentation remains disabled pending privacy review. Deletion audit still depends on durable deletion integration. Unit/integration tests and trace continuity remain NOT RUN / DEFERRED.
