# QA-0003 — Solution Architect blocker and dependency review
# QA-0003 — Rà soát blocker và dependency của Solution Architect

- **Status / Trạng thái:** Architecture review recorded; implementation handoffs active / Đã ghi nhận review kiến trúc; handoff implementation đang hoạt động
- **Owner / Phụ trách:** Solution Architect
- **Review date / Ngày review:** 2026-12-22
- **Source master / Master nguồn:** `8dca29a64727e89160fa179425a3ea874ccb063f`
- **Related / Liên quan:** ADR-0001, task-ledger.md, ISSUE-0002, ISSUE-0004, ISSUE-0005, ISSUE-0006, ISSUE-0007, ISSUE-0008, ISSUE-0010, ISSUE-0011, QA-0001, QA-0002

## Scope inspected / Phạm vi đã kiểm tra

Inspected the recursive master tree and tracked documentation under `docs/`: architecture ADR, external architecture/plan/cost documents, all issue and QA Markdown files, task ledger, and the three draw.io diagrams. Also inspected OpenAPI contracts, shared port interfaces, PostgreSQL migrations, doc-service production entrypoint and `DocumentService`, latest commits, open PRs and implementer branches.

Đã kiểm tra recursive tree của master và tài liệu trong `docs/`: ADR kiến trúc, tài liệu architecture/plan/cost, toàn bộ issue/QA Markdown, task ledger và ba sơ đồ draw.io. Đồng thời kiểm tra OpenAPI contracts, shared port interfaces, PostgreSQL migrations, production entrypoint và `DocumentService`, commit mới nhất, PR đang mở và branch của implementer.

No tests, CI, workflows, lint, type checks, builds, Helm/CDK commands, deployments or cloud operations were run.

Không chạy test, CI, workflow, lint, type check, build, lệnh Helm/CDK, deploy hoặc thao tác cloud.

## Blocker findings and handoffs / Blocker và bàn giao

### B1 — F2.1 durable repository is the critical path (BLOCKER)

**Evidence:** On master, `DocumentService` still stores documents, jobs, ACL, principal groups and tenant ACL versions in process dictionaries. The production entrypoint constructs it without a repository. Shared `rag-contracts/ports/interfaces.py` has no document repository port. SQL tables exist, but no durable repository adapter or transactional outbox wiring is present.

**Implementer 1 (odd tasks) — next action:**
1. Add one shared async repository port under `packages/rag-contracts`; define the domain records and method contracts once.
2. Implement PostgreSQL adapter and inject it in the production doc-service entrypoint.
3. Cover atomic document/version/owner-ACL creation; tenant-scoped reads; compare-and-set status transitions; idempotent job + outbox; tenant `acl_version` and `active_index`; manifest access; deletion-operation progress.
4. Add per-document `document_acl.acl_revision`; keep tenant `tenants.acl_version` separate.
5. Use transaction-local tenant context and a write-capable role. S3 HEAD/checksum occurs outside the transaction; job + outbox commit together; SQS publish follows commit.

**Implementer 2 (even tasks) — handoff:** Consume this exact port for F2.2/F2.4 and F3.4 integration. Do not create another repository or bypass the manifest FK. Continue fake-adapter coordinator/test work that does not depend on the production adapter.

**Bằng chứng:** Trên master, `DocumentService` vẫn lưu document, job, ACL, group và tenant ACL version bằng dictionary trong process. Production entrypoint chưa inject repository. Shared `rag-contracts/ports/interfaces.py` chưa có document repository port. Có SQL table nhưng chưa có PostgreSQL repository adapter hoặc transactional outbox wiring.

**Implementer 1 (task lẻ) — việc tiếp theo:** tạo một async repository port dùng chung; triển khai PostgreSQL adapter và inject vào production doc-service; hỗ trợ atomic document/version/owner ACL, read theo tenant, status CAS, idempotent job + outbox, tenant `acl_version`/`active_index`, manifest và deletion progress; thêm `document_acl.acl_revision` riêng; dùng transaction-local tenant context và DB role có quyền ghi.

**Implementer 2 (task chẵn) — bàn giao:** dùng đúng port này cho F2.2/F2.4 và tích hợp F3.4. Không tạo repository thứ hai hoặc bypass FK manifest. Có thể tiếp tục coordinator/test với fake adapter ở phần độc lập.

### B2 — F3.4 manifest is implemented only on draft PR #18; F2.1 still blocks integration

PR #18 contains the manifest writer, production injection/fail-closed behavior and PostgreSQL integration test artifacts. It remains draft, is seven commits behind master, and is not merged. The FK to `document_versions` is still not satisfied by master. QA-0002's implementation response addresses QA-01 and authors QA-03 coverage, but the review disposition remains pending re-review.

**Implementer 2:** Keep PR #18 draft. Rebase/apply only after F2.1 shared repository/version creation is available; preserve the FK. Verify complete manifest persistence before INDEXED and retain old-version cleanup as a separately tracked acceptance item. Tests remain NOT RUN / DEFERRED.

PR #18 đã có manifest writer, production injection/fail-closed và integration-test artifacts. PR vẫn draft, chậm master 7 commit và chưa merge. FK tới `document_versions` vẫn chưa được đáp ứng trên master. Phản hồi QA-0002 đã xử lý QA-01 và bổ sung coverage QA-03, nhưng disposition vẫn chờ review lại.

**Implementer 2:** giữ PR #18 draft; chỉ rebase/apply sau khi F2.1 có shared repository và version creation; giữ nguyên FK. Bảo đảm ghi manifest đầy đủ trước INDEXED; old-version cleanup tiếp tục là acceptance item riêng. Tests NOT RUN / DEFERRED.

### B3 — F2.4 coordinator PR #20 is stacked and not end-to-end

PR #20 contains a repository-port-driven deletion coordinator and fake-adapter tests, but its base is the F3.4 feature branch, not master. It remains draft and does not wire a production durable repository or delete endpoint.

**Implementer 2:** Continue only against the ADR-0001 shared port; do not merge PR #20 before F2.1 + F3.4 integration. Refresh the stacked dependency chain safely after parent work lands. Preserve fail-closed behavior for missing manifest and idempotent per-step progress. Never perform an S3-only delete.

PR #20 có deletion coordinator theo repository port và fake-adapter tests, nhưng base là branch F3.4 chứ không phải master. PR vẫn draft và chưa nối production durable repository/delete endpoint.

**Implementer 2:** tiếp tục theo shared port trong ADR-0001; không merge PR #20 trước khi tích hợp F2.1 + F3.4. Cập nhật dependency chain an toàn sau khi parent work được merge. Giữ fail-closed khi thiếu manifest và per-step progress idempotent. Không triển khai kiểu chỉ xóa S3.

### B4 — F1.3 provider exists on PR #22; F7.3 and task 0.3 remain

PR #22 adds the provider-neutral Client Credentials port/HTTPX adapter, RFC 8707 resource, scope normalization, explicit client auth methods and resource+scope token cache. It is draft, one commit behind master and reports mergeable=false. F7.3 downstream query-api/doc-service wiring is not present. Task 0.3 remains an operator verification of Cognito RFC 8707/resource-audience support; use the documented Keycloak fallback if unsupported.

**Implementer 1:** refresh PR #22 from latest master without force-push; continue F7.3 wiring with fake issuer tests. Keep `QUERY_API_RESOURCE_URL` separate from `MCP_RESOURCE_URL`; never forward MCP user bearer tokens. Do not provision real credentials before task 0.3 is answered.

PR #22 bổ sung provider-neutral Client Credentials port/HTTPX adapter, RFC 8707 resource, chuẩn hóa scope, client auth rõ ràng và cache theo resource+scope. PR vẫn draft, chậm master 1 commit và báo mergeable=false. F7.3 downstream wiring chưa có. Task 0.3 vẫn cần operator xác minh Cognito có hỗ trợ RFC 8707/resource-audience hay không; nếu không, dùng fallback Keycloak đã ghi trong plan.

**Implementer 1:** cập nhật PR #22 theo master mới nhất, không force-push; tiếp tục F7.3 với fake issuer tests. Giữ riêng `QUERY_API_RESOURCE_URL` và `MCP_RESOURCE_URL`; không forward bearer token của MCP user. Chưa provision credential thật trước khi task 0.3 có kết quả.

### B5 — Remaining implementation work, not external blockers

- **F5.4 / ISSUE-0007:** resolve tenant-specific `active_index` from PostgreSQL for both query and ingestion. Implementer 1 owns; use existing `tenants.active_index`; environment fallback only for isolated tests.
- **F5.3 / ISSUE-0008:** implement additive async provider streaming port/adapters; preserve `generate()`; keep SSE event ordering and cancellation/error semantics.
- **F2.2 / ISSUE-0006:** Implementer 2 uses F2.1 port + QA-0001 outbox contract; `acl_revision` is per-document and `acl_version` is tenant-wide; reload current ACL from DB and keep authoritative post-check.
- **F9 / ISSUE-0005:** no CDK app exists on master; Helm chart exists but render/eval image acceptance is pending. EKS construct compatibility spike 0.5 gates only EKS-specific construct choice, not independent network/data/observability CDK work.
- **F11.1 / ISSUE-0010:** W3C context and partial audit exist; OTel SDK/exporter and MCP/document/ACL/SQL audit coverage remain incomplete.
- **F4.3/F6.3, F8.2, F10.2, F11.2:** implementation/test artifacts are present on master, but acceptance remains pending where test or environment evidence has not been run.

Các việc còn lại là implementation, không phải blocker bên ngoài: F5.4 cần active index theo tenant cho query/ingest; F5.3 cần streaming incremental; F2.2 dùng F2.1 + QA-0001; F9 thiếu CDK app nhưng EKS spike không được chặn network/data/observability độc lập; F11.1 còn thiếu OTel SDK/exporter và audit coverage đầy đủ. F4.3/F6.3, F8.2, F10.2, F11.2 có implementation/test artifacts nhưng chưa acceptance khi chưa có validation evidence.

## Branch and PR snapshot / Trạng thái branch và PR

- PR #18: draft; F3.4; head `e71e1498fb3bc853e5f384f383c21ad0ce5a45d4`; 7 commits behind master.
- PR #20: draft; F2.4; stacked on PR #18 branch; 25 commits ahead / 7 behind master.
- PR #22: draft; F1.3; head `7ce8f44012818f96c25d9ee44db738283b910754`; 16 commits ahead / 1 behind master; mergeable=false reported.
- `feat/rag-mvp-implementer-1-latest`: zero unique commits, 31 behind master; not current active work.
- Stale Implementer 2 branches for F4.3/F6.3/F7.2 are behind master with no unique commits; use current master state and do not merge stale branches.

## Merge/validation policy / Chính sách merge và validation

- No PR was merged in this review. Do not merge stacked PR #20 before its F2.1/F3.4 prerequisites are integrated.
- Do not run tests, GitHub Actions/CI, lint, type checks, builds, Helm/CDK validation or deployments under the current instruction.
- Keep all validation labels **NOT RUN / DEFERRED**. Authored tests are not passing evidence.
- Preserve user direction not to re-enable workflows. No workflow files or settings were changed.

- Không merge PR nào trong lượt review. Không merge PR #20 trước khi tích hợp dependency F2.1/F3.4.
- Không chạy tests, GitHub Actions/CI, lint, type check, build, Helm/CDK validation hoặc deploy theo chỉ thị hiện tại.
- Giữ trạng thái validation **NOT RUN / DEFERRED**. Test đã viết không đồng nghĩa test đã pass.
- Không re-enable workflow. Không thay đổi file hoặc setting workflow.


## Delta review — PR #24 / Rà soát bổ sung — PR #24 (2026-12-22)

Master advanced to `c1e2a249bfe3e4555a01789623dbd31cb64d021f`. Implementer 1 opened draft PR #24 directly against this master. It introduces the shared async `DocumentRepository` port, immutable records, migration 003 with per-document ACL revision, tenant-RLS outbox and deletion-operation table, plus structural contract/migration tests. This is useful F2.1 foundation progress; it does not complete F2.1 because the PostgreSQL adapter, atomic implementations and production injection remain absent.

A new contract review is recorded in [QA-0004](QA-0004-pr24-repository-contract-review.md): explicit atomic deletion lifecycle/progress methods are missing, and the outbox dispatcher's cross-tenant claim model is underspecified under FORCE RLS. Implementer 1 owns the PR #24 contract fixes and remaining adapter/wiring. Implementer 2 must align PR #20/F2.4 to the shared lifecycle methods and preserve F3.4's document-version FK.

PR #18 remains draft and depends on F2.1; PR #20 remains draft and stacked on PR #18; PR #22 remains draft with F7.3 downstream wiring and task 0.3 operator verification outstanding. No PR was merged in this review.

Master advanced tới `c1e2a249bfe3e4555a01789623dbd31cb64d021f`. Implementer 1 đã mở PR #24 draft trực tiếp từ master này. PR bổ sung shared async `DocumentRepository`, immutable records, migration 003 gồm ACL revision theo document, outbox có tenant RLS và bảng deletion operation, cùng structural contract/migration tests. Đây là tiến triển nền tảng F2.1 nhưng chưa hoàn tất F2.1 vì PostgreSQL adapter, atomic implementations và production injection còn thiếu.

QA mới được ghi tại [QA-0004](QA-0004-pr24-repository-contract-review.md): thiếu method atomic cho deletion lifecycle/progress và chưa rõ mô hình claim outbox cross-tenant dưới FORCE RLS. Implementer 1 xử lý contract PR #24 và adapter/wiring còn lại. Implementer 2 đồng bộ PR #20/F2.4 theo lifecycle methods dùng chung và giữ FK document-version của F3.4.

PR #18 vẫn draft và phụ thuộc F2.1; PR #20 vẫn draft, stacked trên PR #18; PR #22 vẫn draft, còn thiếu F7.3 downstream wiring và operator verification task 0.3. Không merge PR nào trong lượt review.
