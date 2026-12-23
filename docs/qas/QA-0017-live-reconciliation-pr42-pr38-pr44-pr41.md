# QA-0017 — Live reconciliation of durable repository, streaming, auth/audit and network candidates
# QA-0017 — Đối chiếu trực tiếp các candidate repository bền vững, streaming, auth/audit và network

- Date / Ngày: 2026-12-22
- Status / Trạng thái: Source-level coordination decision; runtime acceptance deferred / Quyết định điều phối ở cấp source; nghiệm thu runtime để sau
- Verified master / Master đã xác minh: `d71aa0f854b0ba046a4e26db745131145c1e4406`
- Related / Liên quan: PR #42, #38, #44, #43, #41; ADR-0001; ISSUE-0002, ISSUE-0004, ISSUE-0005, ISSUE-0007, ISSUE-0008, ISSUE-0010.

## 1. Current evidence / Bằng chứng hiện tại

GitHub PR inventory and compare results against `master` at this review:

| PR | Scope | Ahead / Behind | Source decision |
|---|---|---:|---|
| #42 | I1 F2.1/F2.3 durable repository | 26 / 0 | Current F2.1 candidate; supersedes #39 for integration. |
| #38 | I2 F5.4 streaming/cache | 17 / 7 | Implementation candidate; refresh owned code paths and omit stale docs. |
| #44 | I1 F1.3/F7.3 + F11.1 integrated auth/audit | 57 / 7 | Do not merge as-is; refresh/reapply owned source paths because branch diverged. |
| #43 | I1 F11.1 observability | 15 / 0 | Fresh-master observability source candidate; integrate with auth changes deliberately. |
| #41 | I1 F9.1 network foundation | 12 / 0 | Fresh-master network-only CDK source candidate; EKS remains gated. |

Các số ahead/behind là kết quả compare tại lượt này, không phải kết luận mergeability hoặc validation.

## 2. F2.1/F2.3 decision — PR #42 / Quyết định F2.1/F2.3 — PR #42

PR #42 is the current fresh-master candidate. Its PR description reports all 27 shared `DocumentRepository` protocol methods implemented, migration 003, PostgreSQL adapter, production `build_app()` injection, durable `DocumentService`, event-type-scoped outbox claims, deletion state-drift guards, replay authorization and authored PostgreSQL integration tests.

I1 must continue source review against the exact PR #42 head:
1. Confirm every protocol method has an adapter implementation with matching signature and tenant scope.
2. Inspect every transaction for transaction-local `SET LOCAL app.tenant_id`; confirm connection-pool safety and write-role separation.
3. Review upload/job/outbox transaction boundaries: S3 HEAD/checksum outside DB transaction; job + outbox atomic in PostgreSQL; SQS publish post-commit and at-least-once safe.
4. Review deletion begin/retry/replay authorization, operation/document state guards, atomic CSV cleanup, exact persisted vector manifest IDs and exact S3 object/version identity.
5. Review production startup fail-fast behavior and ensure in-memory persistence is test-only.
6. Keep source acceptance distinct from runtime acceptance. No tests or migrations may be run in this environment.

PR #39 is superseded as the current F2.1 integration candidate. Do not close or rewrite old branches merely for tidiness; keep them as historical source references unless their owner chooses otherwise.

PR #42 là candidate F2.1 fresh-master hiện tại. PR description ghi nhận đủ 27 method shared port, migration 003, adapter PostgreSQL, production injection, outbox event-type filtering, deletion guards và test source. I1 phải review chữ ký/tenant scope, transaction-local RLS, outbox semantics, deletion authorization/retry và production wiring. Không chạy test/migration; chưa được tuyên bố F2.1 hoàn thành runtime.

## 3. F5.4 decision — PR #38 / Quyết định F5.4 — PR #38

The F5.4 source candidate includes typed additive streaming while preserving `generate()`, provider adapters for OpenAI/Anthropic/Bedrock, incremental SSE, terminal success/error semantics, cancellation cleanup, completed-only caching, tenant/principal/ACL/index cache identity and lazy quota mapping.

The branch is 17 ahead / 7 behind current master. I2 must create/refresh from latest master and reapply only:
- provider stream implementations and shared stream DTO/port;
- query API SSE and quota integration;
- tenant active-index read projection/cache identity;
- F5.4 unit/contract test source.

Do not carry stale ISSUE-0007, ISSUE-0008 or task-ledger snapshots from the feature branch. Keep `generate()` backward-compatible. Do not mark SSE done on provider error or client cancellation. Cache only after final successful completion. The tenant active-index reader is a read-only projection over the existing authoritative tenant setting; do not add a second write store.

F5.4 source đã có incremental stream, SSE, cancellation, completed-only cache và tenant-aware cache. I2 phải refresh/reapply đúng file sở hữu, không lấy tài liệu cũ. Giữ tương thích `generate()`, không phát done giả khi lỗi/hủy, và không tạo write store active-index thứ hai.

## 4. F1.3/F7.3 and F11.1 integration / Tích hợp auth và observability

PR #44 combines the identity delegation source from #35 and observability/audit source from #43. It is 57 ahead / 7 behind and includes stale docs. Do not merge it as-is. I1 owns the integration because both concerns touch MCP host wiring.

Reapply the owned auth and observability source paths onto latest master, preserving both:
- server-owned Client Credentials bearer plus separate short-lived RS256 identity assertion; exact audience/actor/scope checks and Redis one-time `jti` replay protection;
- `AuditedMcpBackend` wrapper, OTel SDK/OTLP HTTP exporter, ASGI/HTTPX/SQS spans and bounded audit events.

Do not overwrite `services/mcp-server/rag_mcp_server/main.py` wholesale from either PR. Preserve current master documentation. Botocore/Boto3 instrumentation remains disabled pending privacy review. Do not log bearer tokens, assertions, secrets, prompts, document contents, raw SQL or exception messages.

Important: MCP still registers `UnavailableMcpBackend` in the current auth PR description. Therefore F7.3 is not end-to-end complete. I2 owns F7.2 concrete backend and typed tool/resource/prompt integration; I1 owns auth primitives and audit middleware/wrapper. I2 must consume I1's downstream auth port and must not create a second token provider.

PR #44 gộp auth và observability nhưng branch diverged và có tài liệu cũ; I1 phải reapply source lên master, giữ đồng thời auth và audit wrapper. MCP vẫn dùng UnavailableMcpBackend, do đó F7.3 chưa end-to-end. I2 triển khai backend F7.2 bằng auth port đã có, không tạo token provider mới.

## 5. F9.1 network source / Source network F9.1

PR #41 is 12 ahead / 0 behind and contains a CDK application skeleton plus VPC/network foundation. Keep the task 0.5 EKS compatibility boundary: no EKS cluster/node groups, LB controller, CSI or IRSA until the architecture decision explicitly allows them. No CDK synth, test, bootstrap, diff or deploy is permitted in this run.

## 6. Explicit ownership and next queue / Phân công và hàng đợi tiếp theo

**Implementer 1 — odd IDs**
1. F2.1/F2.3: PR #42 source review and remaining code-only corrections; no runtime gate.
2. F1.3/F7.3 + F11.1: fresh-master integration of #35/#43 via the #44 source map; preserve auth + audit behavior; F7.3 remains partial until concrete backend is wired by I2.
3. F9.1: continue network stack source on #41; keep EKS gated by task 0.5.
4. F5.3 and remaining odd tasks.

**Implementer 2 — even IDs**
1. F5.4: refresh PR #38; preserve provider compatibility, SSE terminal semantics, cancellation, quota and cache isolation.
2. F3.4: durable manifest using the shared DocumentRepository; preserve document-version FK; persist manifest before INDEXED; deterministic exact IDs and old-version cleanup.
3. F2.2: ACL worker uses event-type-specific outbox claim and shared distributed lease/fencing; check revision before/after batches; reconcile latest DB ACL; no Pinecone CAS claim.
4. F2.4: deletion coordinator consumes shared repository and persisted manifest; no private DeletionRepository.
5. F7.2: concrete MCP backend for approved four tools, three resources and two prompts; typed bounded DTOs; tenant from verified context only; per-resource ACL checks. No new routes until source contract is approved.

No file/task overlap: I1 owns document repository/migration/doc-service, auth primitives and observability host integration, and network CDK; I2 owns query streaming/cache, manifest/ACL/deletion workers and MCP capability backend.

## 7. Validation and safety / Kiểm chứng và an toàn

All unit/contract/integration tests, lint, type-check, build, migrations, GitHub Actions/CI, Helm/CDK validation, deployment and cloud operations remain **NOT RUN / DEFERRED** because no runnable environment is available and the user explicitly prohibits these operations. No PR was merged, no force-push was performed, no workflow or schedule was changed.

Mọi kiểm tra và thao tác phụ thuộc môi trường đều **NOT RUN / DEFERRED**. Không merge PR, không force-push, không thay đổi workflow hoặc lịch automation.


## Focused source spot-check — PR #42 / Kiểm tra source trọng điểm — PR #42

Directly fetched the PR #42 shared port and PostgreSQL adapter. The current protocol declares **28 public async methods** (not 27 as stated in the PR description), and the adapter exposes matching method names: no missing or extra public method names were found by source inventory. `get_ingest_context()` delegates to `get_document()` and `get_active_index()`; `get_status()` delegates to `get_document()`, so these two composed methods inherit tenant-scoped transactions from their callees. The remaining adapter methods open the transaction-local tenant helper directly. This is a name/signature inventory only, not proof of semantic correctness or runtime behavior.

Đã fetch trực tiếp shared port và adapter PR #42. Port hiện khai báo **28 public async methods** (không phải 27 như mô tả PR); adapter có đủ tên method tương ứng. Hai method `get_ingest_context()` và `get_status()` gọi các method đọc đã có transaction tenant-scoped; các method còn lại gọi helper transaction tenant-local. Đây chỉ là kiểm kê method/source, không chứng minh behavior hoặc runtime.

**Required PR description correction / Yêu cầu sửa mô tả PR:** update the count from 27 to 28, or explain explicitly if one method is intentionally excluded from the claimed count. Keep this correction source-only; no validation command is needed.


## Final freshness after SA documentation commits / Độ mới cuối sau commit tài liệu SA

After the QA/issue/ledger commits, compare against current master (tip `4735debe3ec6271a18c0a3a6ae7305b26af98b96`) reports: PR #42 = 26 ahead / 7 behind; PR #38 = 17 / 14; PR #44 = 57 / 14; PR #43 = 15 / 7; PR #41 = 12 / 7. The behind counts include SA documentation commits after the common base; they are not proof of source conflicts. Refresh/reapply only owned source/test paths from latest master and preserve current docs. Stop if new source hunks cannot be reconciled. No force-push.

Sau commit QA/issue/ledger, compare với master mới nhất: #42 = 26/7; #38 = 17/14; #44 = 57/14; #43 = 15/7; #41 = 12/7. Các commit behind gồm tài liệu SA mới, không tự động đồng nghĩa source conflict. Refresh/reapply riêng source/test thuộc quyền sở hữu trên master mới nhất, giữ nguyên docs hiện hành và dừng nếu có hunk source mới chưa giải quyết được.


## Superseding reconciliation — PR #42/#44/#45/#46 (2026-12-22 17:01 +07:00) / Đối chiếu thay thế — PR #42/#44/#45/#46

This section supersedes the earlier PR #38/#43/#41 integration targets and stale base references where newer PR descriptions identify the latest master `50ac0cf7323244612daddb29f892f177d4e8aa58`:

- I1 F2.1/F2.3: PR #42 remains candidate, but its recorded base is `d71aa0f...`; refresh/compare against `50ac0cf...` before integration. Its latest description says **28** protocol methods and matching adapter methods; this supersedes the earlier 27-method statement. Source review and runtime acceptance remain incomplete.
- I1 F1.3/F7.3 + F11.1: PR #44 is the current integrated source candidate. QA-0018 resolves its scope question with an explicit Cognito-only provider mapper while retaining canonical internal/assertion scopes. F7.3 remains incomplete until the I2 concrete backend consumes downstream auth.
- I1 F9.1/F9.2: PR #46 is the combined network/data source candidate based on `50ac0cf...`; PR #41 is a source predecessor. Keep EKS gated by task 0.5, Cognito app-client/resource-server provisioning gated by task 0.3, Route53/ACM/domain user-owned, and observability separate.
- I2 F5.4: PR #45 is the latest fresh-master reapplication; PR #38 is source/history reference only. I2 continues #45 and does not maintain two parallel F5.4 integration branches.

Earlier statements in this QA that PR #42 had 27 methods or that #38/#43/#41 were the newest integration targets are superseded by this section and QA-0018. All validation remains NOT RUN / DEFERRED.

Phần này thay thế target PR #38/#43/#41 và các base cũ khi mô tả PR mới xác định master `50ac0cf...`: #42 cần refresh và hiện có 28 method; #44 là tích hợp auth/audit và áp dụng QA-0018; #46 là network/data; #45 là F5.4 target duy nhất. #38/#41/#43 giữ làm source reference. Các gate 0.3/0.5 và validation NOT RUN / DEFERRED vẫn giữ nguyên.
