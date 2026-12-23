# QA-0007 — Review of the first PostgreSQL adapter slice (PR #29)
# QA-0007 — Rà soát lát cắt PostgreSQL adapter đầu tiên (PR #29)

- **Status / Trạng thái:** PROGRESS ACKNOWLEDGED — CHANGES REQUIRED; F2.1 remains IN PROGRESS / GHI NHẬN TIẾN ĐỘ — CẦN TIẾP TỤC; F2.1 vẫn ĐANG THỰC HIỆN.
- **Review date / Ngày review:** 2026-12-22
- **Master inspected / Master đã kiểm tra:** `bf873025c3e48fc4c6eb522914df6d2d689a3eb5`
- **PR #29 head / HEAD PR #29:** `60b76790a6465253ec9a088ff15d6c6d6becc4c4`
- **Compare / So sánh:** PR #29 is 14 commits ahead and 0 behind master at review; draft/open.
- **Related:** F2.1, F2.2, F2.3, F2.4, F3.4; ISSUE-0002, ISSUE-0006, ISSUE-0011; QA-0001, QA-0005, QA-0006; ADR-0001.

## 1. Evidence and accepted progress / Bằng chứng và tiến độ được ghi nhận

PR #29 is the first executable PostgreSQL adapter slice, not merely a contract/schema PR. Its branch carries the reviewed shared `DocumentRepository` port and migration 003, then adds:

- Atomic tenant-scoped creation of document + version + initial owner ACL.
- Tenant-scoped document/status/ingest-context reads.
- Compare-and-set status transition.
- Tenant active-index read and compare-and-set update.
- Full-key chunk-manifest read/write with empty/duplicate ID validation and document-version FK retained.
- Transaction-local `app.tenant_id` for every operation implemented in this slice; FORCE RLS retained.
- Direct `psycopg[binary]` dependency, constrained DML grants, and disposable-PostgreSQL integration test source.
- Migration table/policy for `tenant_principal_groups`; this is schema progress, not proof that the port methods are implemented.

PR #29 là lát cắt PostgreSQL adapter có thể thực thi đầu tiên, không còn chỉ là contract/schema. Branch mang theo shared port và migration 003 đã review, đồng thời bổ sung các chức năng nêu trên. Bảng/policy `tenant_principal_groups` mới chỉ là schema, chưa chứng minh các method port đã được implement.

## 2. Remaining F2.1/F2.3 acceptance gaps / Khoảng trống nghiệm thu còn lại

The PR description and source reviewed for this slice explicitly leave the following incomplete:

1. `complete_upload`: verify S3 HEAD/checksum outside the DB transaction; atomically persist/reuse ingest job + outbox; publish to SQS only after commit.
2. `update_acl`: atomically update ACL, increment per-document `acl_revision` and tenant `acl_version`, and insert `document.acl.sync.requested` outbox event.
3. Durable principal-group operations: `set_principal_groups`, `resolve_acl`, and `can_access`; migration table alone is insufficient.
4. Outbox claim/ack/release with tenant RLS, bounded lease, worker ownership and safe retry.
5. ACL sync lease methods with owner + monotonically increasing fencing token.
6. Deletion lifecycle, trusted deletion context, CSV cleanup and durable per-step progress.
7. Production `build_app()/DocumentService` injection. Current master still uses in-memory state; PR #29 does not yet replace that production path.
8. Behavioral coverage for RLS, cross-tenant denial, FK, CAS, rollback, outbox idempotency and lease/deletion ownership.

PR #29 vẫn thiếu các phần trên: `complete_upload`, ACL+revision+outbox transaction, principal-group resolution, outbox dispatcher repository methods, distributed lease, deletion lifecycle/CSV cleanup và production injection. Cần behavioral coverage cho RLS, tenant isolation, FK, CAS, rollback, idempotency và ownership.

## 3. Architecture decisions / Quyết định kiến trúc

- Keep one shared async `DocumentRepository` port in `rag-contracts`; no parallel repository in Implementer 2 branches.
- All tenant-scoped PostgreSQL work must set transaction-local `app.tenant_id`; do not use `rag_readonly` for writes.
- `tenants.acl_version` remains tenant-wide; `document_acl.acl_revision` remains per-document. Do not collapse them.
- Job + outbox insert is one PostgreSQL transaction; SQS publish is post-commit and not atomically coupled to PostgreSQL.
- Keep the manifest FK to durable document version. Never mark a version INDEXED before vector upsert and complete manifest persistence.
- Keep the PR draft and F2.1/F2.3 unchecked until adapter coverage and production wiring are complete.

Giữ một shared port duy nhất; mỗi transaction tenant phải set `app.tenant_id`; không dùng role read-only cho write. Giữ riêng tenant `acl_version` và document `acl_revision`. Job + outbox cùng transaction PostgreSQL; publish SQS sau commit. Giữ FK manifest → document version và chỉ INDEXED sau khi upsert vector + persist đủ manifest.

## 4. Branch and dependency handoff / Branch và bàn giao dependency

- **Implementer 1 — F2.1/F2.3:** continue PR #29. Implement the missing port methods and production injection. PR #29 is 14 ahead / 0 behind master at this review; recheck the live refs before any update. Do not claim F2.1 complete.
- **Implementer 2 — F2.2:** PR #25 is 14 ahead / 19 behind master and diverged; its diff includes F2.1-owned port/migration/contract-test files. Reapply only F2.2-owned files onto the current shared port; do not merge its stale copies of shared contract/migration/docs. Follow QA-0006 for lease/reconciliation semantics.
- **Implementer 2 — F2.4:** PR #23 is 5 ahead / 19 behind master and diverged. Reapply only coordinator/tests onto the shared port; do not keep a duplicate `DeletionRepository`.
- **Implementer 2 — F3.4:** PR #18 is 16 ahead / 32 behind master and diverged. Reapply only manifest worker files after confirming the current F2.1 interface; preserve FK and old-version cleanup acceptance.
- PR #27 is contract-only and older than PR #29. Avoid merging PR #27 and #29 independently; keep the contract history carried forward in PR #29.

Implementer 1 tiếp tục PR #29, bổ sung method còn thiếu và production injection. Implementer 2 phải tách đúng file thuộc F2.2/F2.4/F3.4 khi refresh; không mang bản sao port/migration/docs cũ vào master. PR #27 chỉ là contract cũ; không merge độc lập cùng PR #29.

## 5. Validation / Kiểm chứng

Unit, contract and PostgreSQL integration tests are authored but **NOT RUN / DEFERRED**. Migration execution, lint, type-check, build, GitHub Actions, Helm/CDK validation, deployment and cloud operations are **NOT RUN / DEFERRED**. No validation pass is claimed.

Unit/contract/PostgreSQL integration tests đã có source nhưng **CHƯA CHẠY / HOÃN**. Migration, lint, type-check, build, GitHub Actions, Helm/CDK, deployment và cloud operations đều **CHƯA CHẠY / HOÃN**. Không tuyên bố validation đã pass.
