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


## Fresh-master source status — PR #43 and integrated PR #44 (2026-12-22) / Trạng thái source fresh-master — PR #43 và PR tích hợp #44 (2026-12-22)

PR #43 is a fresh-master F11.1 source candidate (15 ahead / 0 behind master at review) with OTel SDK/OTLP HTTP exporter, ASGI/HTTPX/SQS tracing and bounded audit coverage. PR #44 integrates it with PR #35 auth source but is 57 ahead / 7 behind and includes stale docs. I1 owns the source reconciliation; preserve both audit wrapper and downstream identity wiring in MCP main.py. Keep Botocore/Boto3 instrumentation disabled pending privacy review. Deletion audit still depends on F2.1/F2.3. OTLP endpoint/credentials and cross-service continuity remain runtime/deployment acceptance, not source blockers. See QA-0017.

PR #43 là candidate source fresh-master cho F11.1. PR #44 tích hợp với auth nhưng diverged; I1 phải đối chiếu và giữ đồng thời audit wrapper và identity wiring. Botocore tiếp tục tắt chờ privacy review. Runtime acceptance vẫn deferred.


## Live SA update — PR #44 integration and scope decision / Cập nhật SA — tích hợp PR #44 và quyết định scope

PR #44 is the latest integrated I1 auth/audit candidate described as based on master `50ac0cf...`. QA-0018 resolves the Cognito scope-format question: preserve canonical colon-delimited internal/assertion scopes and add an explicit Cognito-only finite mapper at the provider boundary. I1 owns that mapper and tests. Keep the MCP audit wrapper and signed identity delegation together in `main.py`; do not overwrite the file from either older PR. Botocore remains disabled pending privacy review; deletion audit still depends on F2.1/F2.3. F11.1 source work may continue; runtime trace continuity and exporter configuration remain deferred.

PR #44 là candidate tích hợp auth/audit mới nhất của I1, mô tả dựa trên master `50ac0cf...`. QA-0018 giải quyết khác biệt format scope Cognito: giữ scope canonical dấu hai chấm trong nội bộ/assertion và thêm mapper Cognito hữu hạn, tường minh tại provider boundary. I1 sở hữu mapper và tests. Giữ audit wrapper MCP cùng signed identity delegation trong `main.py`; không ghi đè file từ PR cũ. Botocore tiếp tục tắt chờ privacy review; deletion audit phụ thuộc F2.1/F2.3. F11.1 source tiếp tục được, runtime trace continuity và exporter config để sau.


## Fresh-master auth/observability candidate — PR #52 / Candidate auth/observability fresh-master — PR #52

PR #52 is the current I1 F1.3/F7.3/F11.1 source candidate, refreshed from master `5f150d5bc15acf11fab6f8d4fef99bb29befa985`. It includes OTel SDK/exporter, ASGI/HTTPX/SQS tracing, bounded audit wrappers and MCP auth/audit host integration. Botocore/Boto3 instrumentation remains disabled pending privacy review. Apply QA-0021: Cognito scope mapper is inbound-user only; downstream M2M service token uses a separate resource-capable issuer. F7.3 remains end-to-end incomplete until I2's concrete F7.2 backend consumes the auth port. No validation is claimed.

PR #52 hiện là candidate source I1 F1.3/F7.3/F11.1, refresh từ master `5f150d5bc15acf11fab6f8d4fef99bb29befa985`. PR gồm OTel SDK/exporter, ASGI/HTTPX/SQS tracing, audit wrapper giới hạn và MCP auth/audit host integration. Botocore/Boto3 instrumentation vẫn tắt chờ privacy review. Áp dụng QA-0021: Cognito mapper chỉ cho inbound user; service token M2M downstream dùng issuer riêng có resource audience. F7.3 chưa end-to-end cho tới khi concrete F7.2 backend của I2 sử dụng auth port. Không tuyên bố validation đã chạy.
