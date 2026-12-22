# QA-0016 — Fresh-master reconciliation of F2.1, F5.4 and F11.1
# QA-0016 — Đối chiếu fresh-master cho F2.1, F5.4 và F11.1

- Date / Ngày: 2026-12-22
- Status / Trạng thái: Source-level review and ownership decision / Đã review source và chốt phân công
- Verified master base / Master đã xác minh: 8e300fcc64d2354d85df608967000d36aec80d86
- Related: PR #39, #38, #40, #35; ISSUE-0002, ISSUE-0004, ISSUE-0007, ISSUE-0008, ISSUE-0010

## 1. Verified candidates / Candidate đã xác minh

Open PR inventory and branch comparisons show three fresh-master candidates, all based on the inspected master SHA above and 0 commits behind at comparison time:
- PR #39, F2.1/F2.3: 9 ahead / 0 behind; exactly the nine QA-0015 paths. It contains the shared repository port, migration source, PostgreSQL adapter, durable service/production injection and authored unit/PostgreSQL integration tests.
- PR #38, F5.4: 17 ahead / 0 behind; F5.4 query/provider/contract/test paths plus ISSUE-0007, ISSUE-0008 and ledger. It adds typed streaming, provider adapters, incremental SSE, cancellation, completed-only cache and tenant-aware active-index projection.
- PR #40, F11.1: 37 ahead / 0 behind; OTel SDK/OTLP HTTP exporter, inbound ASGI and outbound HTTPX spans, W3C propagation, SQS consumer spans and audit coverage for document/ACL/query/MCP/SQL. Botocore instrumentation, deletion audit, deployment exporter configuration and runtime trace continuity remain open.

Ba candidate đều dựa trên cùng SHA master đã kiểm tra và tại thời điểm compare không behind. Đây là review source, không phải validation runtime.

## 2. F2.1 decision / Quyết định F2.1

PR #39 is the current I1 integration candidate replacing PR #33 as the fresh-master reapplication. Its changed-file list matches the nine QA-0015 paths exactly. Keep PR #39 draft and unmerged; do not merge PR #33 or #39 until source review and later runtime acceptance gates are satisfied.

I1 handoff: continue on PR #39; review full DocumentRepository method coverage against adapter and service call sites; preserve transaction-local tenant context, event-type-filtered outbox claims, owner/lease-checked ack/release, deletion progress and atomic CSV cleanup; add/fix source tests for rollback, RLS isolation, idempotency collision, event-type isolation, deletion retries and production injection. Keep F2.1/F2.3 IN PROGRESS.

PR #39 là candidate I1 hiện tại thay PR #33 cho lần reapplication fresh-master. Changed-file list khớp chính xác chín path QA-0015. Giữ draft/chưa merge. I1 tiếp tục PR #39, review method coverage, giữ transaction/RLS/outbox/deletion invariants và bổ sung test source. F2.1/F2.3 vẫn IN PROGRESS.

## 3. F5.4 decision / Quyết định F5.4

PR #38 is the current I2 F5.4 candidate. Its changed paths are isolated from I1 doc-service/repository paths. Preserve additive stream() and generate() compatibility. TenantConfigStore remains a read-only projection over the same tenants.active_index row; I1/F2.1 is the only write owner. Cache identity includes tenant, principal hash, ACL version and active index. Never cache partial/failed streams; cancellation closes upstream resources.

I2 handoff: continue PR #38; review provider terminal/error semantics, cancellation cleanup and exactly-one-done-on-success; confirm quota accounting under lazy iteration and no false done on quota errors. Keep F5.4 IN PROGRESS.

PR #38 là candidate F5.4 hiện tại của I2, tách biệt với repository/doc-service của I1. Giữ stream() additive, generate() tương thích, projection active-index chỉ đọc và cache key đủ tenant/principal/ACL/index. Không cache stream lỗi/dở; cancellation phải đóng upstream. I2 tiếp tục review các acceptance criteria trên.

## 4. F11.1 and same-file integration / F11.1 và tích hợp cùng file

PR #40 is the current I1 F11.1 source candidate. It changes services/mcp-server/rag_mcp_server/main.py, which is also changed by PR #35 F7.3 auth. This is a same-file integration boundary, not a reason to discard either implementation.

I1 handoff: preserve PR #40 audit wrapper and PR #35 auth signer/downstream-auth wiring when reconciling main.py; compare both diffs against master, do not take either file wholesale. Audit only verified actor/tenant/action/target/status; never log prompt/content/token/secret/raw SQL. Keep Botocore instrumentation disabled pending privacy review. Deletion audit depends on F2.1/F2.3. Keep F11.1 IN PROGRESS; OTLP endpoint/credentials and runtime trace continuity remain deployment/runtime dependencies.

PR #40 là candidate F11.1. File main.py cũng bị PR #35 thay đổi. I1 phải giữ cả audit wrapper và auth wiring khi tích hợp, so sánh cả hai diff với master; không lấy nguyên file từ một PR. Botocore tiếp tục tắt chờ privacy review; deletion audit phụ thuộc F2.1/F2.3.

## 5. Ownership and next queue / Ownership và hàng đợi tiếp theo

- Implementer 1 (odd): PR #39 F2.1/F2.3; PR #35 F1.3/F7.3 auth; PR #40 F11.1; then F5.3 and independent F9. I1 owns same-file main.py integration between #35 and #40.
- Implementer 2 (even): PR #38 F5.4; next F3.4 manifest, then F2.2 ACL worker and F2.4 deletion coordinator against PR #39 shared repository port. Keep F7.2 typed MCP backend isolated from I1 auth files.
- No overlap between I1 doc-service adapter/migration and I2 ingest manifest/ACL worker/deletion coordinator/query streaming.
- PR #33 is source reference only; PR #39 is fresh-master replacement. PR #38 is active F5.4 candidate; PR #40 active F11.1 candidate; PR #35 remains F7.3 auth candidate.

- Implementer 1 (task lẻ): PR #39, #35, #40; tiếp theo F5.3 và F9 độc lập. I1 sở hữu tích hợp main.py giữa #35 và #40.
- Implementer 2 (task chẵn): PR #38; tiếp theo F3.4, F2.2, F2.4 dựa trên shared repository của PR #39. F7.2 typed MCP backend không sửa auth files của I1.

## 6. Validation and guardrails / Validation và guardrails

No runnable environment exists. Tests and execution-dependent checks remain NOT RUN / DEFERRED. Do not run tests, builds, lint, type-check, migrations, CI, Helm/CDK validation, deployment or cloud operations. Do not change automation schedules or workflow state. Keep PRs draft/unmerged; never force-push or overwrite concurrent work.

Hiện chưa có môi trường chạy. Tests và mọi execution-dependent checks vẫn NOT RUN / DEFERRED. Không chạy tests/build/lint/type-check/migration/CI/Helm/CDK/deployment/cloud. Không đổi lịch automation hoặc workflow. Giữ PR draft/chưa merge; không force-push hoặc ghi đè công việc đồng thời.

## Post-documentation branch freshness / Độ mới branch sau commit tài liệu

After the four SA documentation commits, the current master ref is 804fe2d824b2c854600f150871b3a712823e2fdf. Recompare results now show:
- PR #39 branch feat/rag-mvp-implementer-1-f2-1-qa15-refresh: 9 ahead / 5 behind.
- PR #38 branch feat/rag-mvp-even-f5-4-query-sse-master-refresh: 17 ahead / 5 behind.
- PR #40 branch feat/rag-mvp-implementer-1-f11-1-otel-sdk-audit: 37 ahead / 5 behind.

The five-behind commits are the SA documentation updates on master, not conflicting implementation paths in the compared file lists. Each implementer should refresh safely onto this master, preserving concurrent source and the latest docs; no force-push. PRs remain draft/unmerged.

Sau bốn commit tài liệu SA, master hiện tại là 804fe2d824b2c854600f150871b3a712823e2fdf. Compare lại:
- PR #39: 9 ahead / 5 behind.
- PR #38: 17 ahead / 5 behind.
- PR #40: 37 ahead / 5 behind.

Năm commit behind là cập nhật tài liệu SA trên master, không phải implementation path xung đột trong file list đã so sánh. Mỗi implementer refresh an toàn lên master mới, giữ source đồng thời và docs mới nhất; không force-push. PR vẫn draft/chưa merge.
