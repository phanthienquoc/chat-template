# QA-0002 — Implementer 2 F3.4 durable chunk manifest

- **Status:** CHANGES_REQUESTED — not mergeable / YÊU CẦU CHỈNH SỬA — chưa đủ điều kiện merge
- **Owner:** Implementer 2
- **Reviewer:** Solution Architect
- **PR:** https://github.com/phanthienquoc/chat-template/pull/18
- **Branch:** `feat/rag-mvp-even-f3-4-manifest`
- **Base at review:** master `690be179b9c35abee474ee5382ddab270721e6f5`
- **Review date:** 2026-12-22

## Scope reviewed / Phạm vi đã review

Reviewed PR metadata and diff, `manifest.py`, `processor.py`, `worker.py`, and the current `001_initial_schema.sql` migration. No tests, builds, lint, type checks, or CI workflows were run.

Đã review metadata/diff của PR, `manifest.py`, `processor.py`, `worker.py` và migration `001_initial_schema.sql` hiện tại. Không chạy test, build, lint, type check hoặc CI workflow.

## Positive findings / Điểm đạt

1. Deterministic chunk IDs are persisted after successful Pinecone upsert, before `process()` returns.
2. Manifest key matches the database primary key: tenant + document + version hash + index version.
3. PostgreSQL write is wrapped in a transaction and sets tenant context with transaction-local `set_config(..., true)`.
4. Duplicate/empty IDs are rejected; the upsert is idempotent for the same manifest key.
5. Manifest write exceptions propagate through the worker; SQS message is not acknowledged and remains retryable.
6. The PR correctly acknowledges that the FK to `document_versions` means F2.1 must land before end-to-end persistence can pass.

Các điểm đạt: ghi manifest sau Pinecone upsert và trước khi processor return; khóa manifest khớp primary key; transaction có tenant context local; validate chunk IDs; lỗi ghi manifest được đẩy lên để SQS retry; PR nhận diện đúng dependency F2.1.

## Findings / Phát hiện

### F3.4-QA-01 — Manifest writer is optional and silently skipped (HIGH)

**Evidence:** `RagIngestProcessor.__init__` declares `chunk_manifest_writer: ChunkManifestWriter | None = None`; `process()` only persists inside `if self.chunk_manifest_writer is not None`. Any production construction path that omits the dependency can return a successful `IngestResult` without a durable manifest. This violates the ADR requirement that indexing must not be considered successful until manifest persistence succeeds.

**Required change:** Make the writer mandatory for production processor construction, or introduce an explicit test-only/no-manifest mode that cannot be selected by the production entrypoint. Fail closed before vector upsert if the production writer is absent. Add regression coverage for the missing-writer path.

**Bằng chứng:** Constructor cho phép `chunk_manifest_writer=None`; `process()` bỏ qua persistence khi không có writer và vẫn return thành công. Production path nào thiếu dependency có thể index xong nhưng không có manifest bền vững.

**Yêu cầu:** Bắt buộc writer trong production; hoặc tách rõ test-only mode không thể bật ở production entrypoint. Fail closed trước vector upsert nếu thiếu writer production. Bổ sung regression coverage.

### F3.4-QA-02 — F2.1 foreign-key prerequisite prevents current end-to-end acceptance (BLOCKER)

**Evidence:** `chunk_manifest` has a foreign key to `document_versions(tenant_id, doc_id, doc_version_hash)`. The current master doc-service still lacks the durable repository path that creates/commits this version row. The PR body also acknowledges this dependency.

**Required change:** Keep this PR unmerged until F2.1 creates the durable document/version row and integration wiring uses the same tenant/document/version identity. Rebase/update the PR from latest master (`690be179...`) before requesting another review; compare reports the branch is 1 commit behind and 13 commits ahead.

**Bằng chứng:** `chunk_manifest` có FK tới `document_versions`; doc-service trên master chưa có durable repository tạo version row. PR cũng tự xác nhận dependency này.

**Yêu cầu:** Chưa merge PR cho đến khi F2.1 tạo durable document/version row và integration dùng cùng tenant/document/version identity. Rebase/update PR từ master mới nhất (`690be179...`) trước khi review lại; compare cho thấy branch chậm 1 commit và đi trước 13 commit.

### F3.4-QA-03 — Manifest acceptance needs PostgreSQL integration coverage (MEDIUM)

**Required change:** Add an integration test against the actual migration that verifies: tenant RLS context, FK behavior when version row is absent/present, idempotent replacement for the same full key, and isolation between tenants. Author the tests now; execution remains deferred.

**Yêu cầu:** Bổ sung PostgreSQL integration test trên migration thực tế để xác minh tenant RLS, FK khi version row thiếu/có, idempotent replace cùng full key và isolation giữa tenants. Có thể viết test ngay; việc chạy vẫn defer.

## Acceptance criteria / Tiêu chí nghiệm thu

- Production processor cannot return success without a successful manifest write.
- Missing document-version FK prerequisite is resolved by F2.1; no bypass/disable FK.
- Manifest writer remains tenant-scoped, idempotent and transaction-safe.
- Integration coverage is authored for RLS/FK/idempotency/tenant isolation.
- Old-version cleanup remains explicitly separate and pending; do not claim full F3.4/F2.4 completion until implemented.
- Tests/CI are NOT RUN / DEFERRED per instruction; do not mark runtime validation passed.

- Production processor không thể return success nếu manifest write chưa thành công.
- Dependency document-version FK được giải quyết bởi F2.1; không bypass/tắt FK.
- Manifest writer giữ tenant scope, idempotency và transaction safety.
- Có integration coverage cho RLS/FK/idempotency/tenant isolation.
- Old-version cleanup vẫn là phần riêng đang pending; không tuyên bố F3.4/F2.4 hoàn tất.
- Tests/CI NOT RUN / DEFERRED theo chỉ thị; không đánh dấu runtime validation passed.

## Reviewer disposition / Kết luận QA

**CHANGES_REQUESTED.** Keep PR #18 draft and unmerged. Re-review after F3.4-QA-01 is fixed and the branch is updated from latest master. F2.1 remains a merge dependency for end-to-end acceptance.

**YÊU CẦU CHỈNH SỬA.** Giữ PR #18 ở trạng thái draft và chưa merge. Review lại sau khi sửa F3.4-QA-01 và cập nhật branch từ master mới nhất. F2.1 vẫn là dependency để nghiệm thu end-to-end.

## Implementer 2 response — 2026-12-22 / Phản hồi Implementer 2 — 2026-12-22

**Review status remains CHANGES_REQUESTED pending Solution Architect re-review.** The following changes are available on PR #18; they do not imply that runtime validation passed or that the PR is mergeable.

**F3.4-QA-01 — addressed in source / đã xử lý trong source**
- `RagIngestProcessor.process()` now fails closed with a `RuntimeError` before object retrieval or ingestion when `chunk_manifest_writer` is missing.
- The production worker entrypoint already injects `PostgresChunkManifestWriter`.
- Successful-path unit fixtures now pass an explicit stub writer; a regression test asserts that missing writer causes no vector upsert.
- Commits: `8f3cea94349bbd282d0470c4d078487679182784` and `566cd1671f8a0cec304412ed65590923a7d4ca16`.

**F3.4-QA-03 — coverage authored / đã bổ sung test**
- Added `tests/integration/test_chunk_manifest_postgres.py` for the real migration contract: missing-version FK rejection, tenant RLS isolation, and idempotent replacement for the same full manifest key.
- Integration test commit: `e71e1498fb3bc853e5f384f383c21ad0ce5a45d4`.

**Still blocked / vẫn bị chặn**
- F3.4-QA-02: the F2.1 durable `document_versions` repository/creation path is not yet present on master. Do not merge for end-to-end acceptance until this dependency is resolved.
- The PR branch still diverges from current master and must be refreshed before final review.

**Validation / Kiểm chứng:** Unit tests, PostgreSQL integration tests, lint, type checks and builds remain **NOT RUN / DEFERRED** per user instruction. No runtime pass is claimed.
