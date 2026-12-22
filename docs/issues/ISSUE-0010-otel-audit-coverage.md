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


## Fresh-master source review — PR #40 / Review source fresh-master — PR #40

PR #40 is the current I1 F11.1 candidate, based on inspected master 8e300fcc64d2354d85df608967000d36aec80d86 and 37 commits ahead / 0 behind at comparison time. It adds OTel SDK/OTLP HTTP exporter, inbound ASGI and outbound HTTPX spans, W3C propagation, SQS consumer spans and audit coverage for document/ACL/query/MCP/SQL paths.

PR #40 là candidate F11.1 hiện tại của I1, dựa trên master đã kiểm tra và 37 commit ahead / 0 behind tại thời điểm compare. Bổ sung OTel SDK/exporter, ASGI/HTTPX spans, W3C propagation, SQS spans và audit cho document/ACL/query/MCP/SQL.

Integration warning: PR #40 and PR #35 both change services/mcp-server/rag_mcp_server/main.py. I1 must preserve both PR #40 audit wrapper and PR #35 auth/downstream wiring by reconciling the two diffs against master; do not replace the file wholesale from either branch. Keep Botocore instrumentation disabled pending privacy review. Deletion audit remains dependent on F2.1/F2.3. OTLP endpoint/credentials and cross-service runtime continuity are deployment/runtime acceptance items, not blockers to source work.

Cảnh báo tích hợp: PR #40 và PR #35 cùng sửa main.py của MCP server. I1 phải giữ cả audit wrapper và auth/downstream wiring bằng cách đối chiếu hai diff với master; không thay nguyên file từ một branch. Botocore tiếp tục tắt chờ privacy review. Deletion audit phụ thuộc F2.1/F2.3. OTLP endpoint/credential và trace continuity runtime là acceptance dependency khi có môi trường.


## F7.3 + F11.1 same-file integration — fresh-master candidate / Tích hợp auth F7.3 + audit F11.1 — candidate fresh-master

The integrated MCP entrypoint retains the F11.1 AuditedMcpBackend wrapper and composes it with the F7.3 Client Credentials token provider, RS256 identity assertion signer and downstream-auth app state. Query-api's dual-credential dependency writes the successfully verified TenantContext to request.state, preserving the audit middleware's verified actor/tenant context. No user token, prompt, content, secret or raw SQL is added to audit payloads.

Botocore instrumentation remains disabled pending privacy review. Deletion audit still depends on durable deletion integration. Tests and trace continuity remain NOT RUN / DEFERRED.
