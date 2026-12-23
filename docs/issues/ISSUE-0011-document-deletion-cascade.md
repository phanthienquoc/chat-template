# ISSUE-0011 — Document deletion cascade lacks durable manifest and repository / Thiếu manifest bền vững và repository cho cascade delete tài liệu

- **Status / Trạng thái:** Implementation in progress; F2.4 destructive scope gated on QA-0030 contract implementation / Đang triển khai; phạm vi destructive F2.4 chờ triển khai contract QA-0030
- **Severity / Mức độ:** High / Cao
- **Affected task / Task ảnh hưởng:** F2.4 (Implementer 2)
- **Related issues / Issue liên quan:** ISSUE-0002 (document persistence), ISSUE-0006 (ACL/vector metadata synchronization)
- **Repository:** `phanthienquoc/chat-template`

## Evidence / Bằng chứng

- `DocumentService` currently stores document records, ACL state, job IDs and statuses in process memory. Restarting the service loses the records needed to authorize and resume a deletion.
- The PostgreSQL schema defines `chunk_manifest`, but the ingestion worker does not persist the IDs returned by Pinecone upsert into that manifest.
- The document service has no durable repository for document versions, CSV dataset registry coordination, deletion state, or transactional outbox.
- The vector store exposes delete-by-ID, but the deletion flow has no trusted persisted manifest from which to obtain the exact chunk IDs.
- The object store can delete an object, but deleting only S3 while leaving Pinecone/CSV SQL data would create an inconsistent and potentially unsafe partial deletion.

- `DocumentService` hiện lưu document record, ACL, job ID và status trong bộ nhớ tiến trình. Khi service restart, các record cần để xác thực và tiếp tục xóa sẽ mất.
- PostgreSQL schema đã có bảng `chunk_manifest`, nhưng ingest-worker chưa ghi các chunk ID trả về từ Pinecone upsert vào manifest.
- Doc-service chưa có repository bền vững cho document version, phối hợp CSV dataset registry, trạng thái deletion hoặc transactional outbox.
- Vector store hỗ trợ delete theo ID, nhưng luồng deletion chưa có manifest đáng tin cậy để lấy chính xác danh sách chunk ID.
- Object store có thể xóa object, nhưng chỉ xóa S3 trong khi Pinecone/CSV SQL còn dữ liệu sẽ tạo trạng thái xóa dở dang và không an toàn.

## Required work / Công việc cần làm

1. Complete the durable PostgreSQL document/version/ACL/job repositories tracked by ISSUE-0002.
2. Persist each successful ingest chunk-ID list into `chunk_manifest` before marking the document indexed.
3. Add an idempotent deletion coordinator that transitions `INDEXED/FAILED → DELETING → DELETED`, increments tenant `acl_version` before data removal, and records per-step progress.
4. Delete vector records only by IDs read from the trusted manifest; do not use broad Pinecone delete-by-filter.
5. Delete the registered CSV dataset view/table using server-generated identifiers and remove its registry row in the same database transaction.
6. Delete raw S3 objects after durable metadata/manifest state is recorded; retry failed external steps without losing the manifest.
7. Add tests for repeated delete requests, partial failure/retry, stale ACL/cache invalidation, tenant isolation, manifest absence and final S3/Pinecone/Postgres absence.

1. Hoàn tất PostgreSQL repository bền vững cho document/version/ACL/job theo ISSUE-0002.
2. Sau khi ingest thành công, ghi danh sách chunk ID vào `chunk_manifest` trước khi đánh dấu document indexed.
3. Thêm deletion coordinator idempotent với luồng `INDEXED/FAILED → DELETING → DELETED`, tăng tenant `acl_version` trước khi xóa dữ liệu và lưu tiến độ từng bước.
4. Chỉ xóa vector theo ID lấy từ manifest đáng tin cậy; không dùng Pinecone delete-by-filter diện rộng.
5. Xóa CSV dataset view/table bằng identifier do server sinh và xóa registry row trong cùng transaction database.
6. Chỉ xóa raw S3 object sau khi metadata/manifest state đã được lưu bền vững; retry external step lỗi mà không làm mất manifest.
7. Bổ sung tests cho delete lặp lại, partial failure/retry, ACL/cache invalidation, tenant isolation, thiếu manifest và xác nhận dữ liệu cuối cùng đã biến mất khỏi S3/Pinecone/Postgres.

## Guardrails / Rào chắn

- Do not expose a delete endpoint that silently performs only an S3 delete.
- Do not mark a document `DELETED` until all required data stores confirm deletion.
- Keep the document inaccessible from the moment `DELETING` is committed.
- Do not execute destructive operations against production or shared cloud resources in this implementation.

- Không mở delete endpoint chỉ xóa S3 một cách âm thầm.
- Không đánh dấu document `DELETED` trước khi các data store bắt buộc xác nhận xóa xong.
- Document phải mất quyền truy cập ngay khi trạng thái `DELETING` được commit.
- Không chạy thao tác destructive lên production hoặc cloud resource dùng chung trong implementation này.

## Current decision / Quyết định hiện tại

F2.4 remains blocked until the durable document repository and chunk-manifest write path are implemented. Continue independent tasks; do not substitute an in-memory-only cascade for the required durable workflow.

F2.4 tiếp tục ở trạng thái blocked cho đến khi có document repository bền vững và đường ghi chunk manifest. Tiếp tục các task độc lập; không thay bằng cascade chỉ chạy trong memory.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §§2–4.

- **Implementer 2 owns F2.4**, but the task has two explicit prerequisites: Implementer 1 must land F2.1 durable document/version/ACL/job repository; Implementer 2 must land F3.4 durable chunk-manifest persistence before document status becomes INDEXED.
- Implementer 2 can proceed now with coordinator/state-machine logic against the shared repository interface and fake adapters. Do not duplicate the F2.1 repository and do not implement a partial S3-only delete.
- First transaction: authorize, set DELETING, increment tenant acl_version and persist deletion operation. Then delete vectors by manifest IDs, delete CSV dataset objects/registry by server-generated identifiers, delete exact S3 object/version, and set DELETED only after every required step succeeds.
- Keep manifest and per-step progress on failure; retries must be idempotent. Missing manifest fails closed and requires reconciliation.
- F2.4 remains blocked for end-to-end acceptance until F2.1 + F3.4 are merged. Independent even tasks remain unblocked.


## Solution Architect current-state reconciliation — 2026-12-22 / Đối chiếu trạng thái hiện tại — 2026-12-22

- F3.4 is no longer accurate as “no manifest write path exists” on the feature branch: draft PR #18 contains the PostgreSQL manifest writer, production worker injection, fail-closed missing-writer behavior and PostgreSQL integration-test artifacts. It is **not merged** and still depends on F2.1's durable `document_versions` row. PR #18 is seven commits behind current master.
- F2.4 coordinator/state-machine code and fake-adapter tests exist on draft PR #20. PR #20 is stacked on the F3.4 branch, not master; it has 25 commits ahead and 7 behind master. It does not yet wire a production durable repository or HTTP delete endpoint.
- Therefore the original prerequisite is refined: F2.4 coordinator implementation can continue against the ADR-0001 shared repository port, but F2.4 end-to-end acceptance remains blocked by F2.1 + integrated F3.4. Do not close this issue or remove the file yet.
- Implementer 1 owns F2.1. Implementer 2 owns F2.4 and must not duplicate the repository adapter. Keep PR #20 draft until its base/dependency chain is refreshed safely after F2.1 lands.
- Tests remain NOT RUN / DEFERRED; no validation pass is claimed.

- F3.4 không còn đúng nếu mô tả là “chưa có đường ghi manifest” trên feature branch: PR #18 draft đã có PostgreSQL manifest writer, production worker injection, fail-closed khi thiếu writer và integration-test artifacts. Tuy nhiên PR chưa merge và vẫn phụ thuộc row `document_versions` bền vững của F2.1. PR #18 chậm master 7 commit.
- Coordinator/state machine F2.4 và fake-adapter tests đã có trên PR #20 draft. PR #20 xếp lớp trên branch F3.4, không base master; đi trước 25 commit và chậm 7 commit. Chưa nối production durable repository hoặc HTTP delete endpoint.
- Vì vậy F2.4 có thể tiếp tục code coordinator theo shared repository port trong ADR-0001, nhưng nghiệm thu end-to-end vẫn bị chặn bởi F2.1 + F3.4 tích hợp. Chưa đóng issue/xóa file.
- Implementer 1 sở hữu F2.1. Implementer 2 sở hữu F2.4 và không được tạo repository adapter thứ hai. Giữ PR #20 draft đến khi cập nhật dependency chain an toàn sau khi F2.1 hoàn tất.
- Tests NOT RUN / DEFERRED; không tuyên bố validation đã pass.


## PR #23 refresh and shared-port alignment — 2026-12-22 / PR #23 được refresh và đồng bộ shared port — 2026-12-22

- Implementer 2 opened refreshed draft PR #23 from master `c1e2a249`, with coordinator and fake-adapter coverage. This supersedes the old stacked PR #20 for current F2.4 review; PR #20 remains stacked on PR #18.
- PR #23's local `DeletionRepository` does not match the shared `DocumentRepository` contract proposed in PR #26: method names/signatures differ, trusted deletion-context retrieval is absent from the shared port, and atomic CSV view/table + registry cleanup + progress recording is not exposed. See QA-0005.
- Implementer 1 must add the narrow shared deletion-context and CSV cleanup contract and enforce tenant+doc binding for idempotency-key reuse. Implementer 2 must adapt the coordinator to that exact shared port and remove its duplicate repository abstraction; do not add SQL to the coordinator.
- Keep the order: commit DELETING + ACL epoch + operation; delete vectors by exact persisted manifest IDs; perform CSV cleanup transactionally where applicable; delete the exact object last; record each step; only complete when all required steps succeed. Missing/invalid manifest fails closed.
- F2.4 orchestration code may progress against fakes, but end-to-end remains blocked by F2.1 adapter/production wiring and F3.4 durable manifest/version integration. Do not close this issue.
- Tests remain NOT RUN / DEFERRED.

## PR #27 shared deletion contract — 2026-12-22 / Shared deletion contract PR #27

PR #27 now exposes `DeletionContext` loaded from trusted tenant-scoped durable rows and `delete_csv_dataset_atomic()` to drop only server-generated identifiers, remove the registry row and record progress in one DB transaction. It also specifies tenant-scoped idempotency key binding to one doc_id; cross-document reuse must conflict. Implementer 2 must refresh PR #23 coordinator against these exact methods and remove its duplicate `DeletionRepository`; keep SQL in the adapter, not the coordinator.

F2.4 can continue orchestration/fake-adapter work, but end-to-end remains blocked on F2.1's real PostgreSQL adapter/production wiring and F3.4's durable document-version + chunk manifest. Keep vector deletion restricted to exact manifest IDs; CSV cleanup is transactional; object deletion is last; missing/incomplete manifest fails closed. PR #23 currently compares 5 ahead / 12 behind master and GitHub reports mergeable=false, so refresh only F2.4-owned paths; never force-push.

PR #27 đã cung cấp DeletionContext đọc từ dữ liệu durable theo tenant và method cleanup CSV nguyên tử. Implementer 2 chuyển coordinator PR #23 sang đúng port, bỏ repository riêng. F2.4 vẫn chưa thể nghiệm thu end-to-end khi adapter F2.1 và manifest/version F3.4 chưa tích hợp.


## PR #29 adapter dependency refresh — 2026-12-22 / Cập nhật dependency adapter PR #29 — 2026-12-22

PR #29 carries the shared `DeletionContext` and `delete_csv_dataset_atomic` port contract, but the PostgreSQL adapter slice does not yet implement deletion lifecycle/progress/context/CSV cleanup. PR #23 is 5 ahead / 19 behind master and diverged. Implementer 2 must reapply only `deletion.py` and its tests against the current shared port; remove any parallel `DeletionRepository`. End-to-end acceptance remains blocked until F2.1 adapter methods and F3.4 durable manifest integration are available and wired. Keep vector deletion by exact manifest IDs, CSV cleanup before object deletion, and DELETED only after all required stores confirm completion.

PR #29 đã mang contract `DeletionContext` và `delete_csv_dataset_atomic`, nhưng adapter chưa implement deletion lifecycle/progress/context/CSV cleanup. PR #23 đang diverged 5 ahead / 19 behind. Implementer 2 chỉ reapply coordinator và tests lên shared port hiện tại, bỏ repository riêng. F2.4 end-to-end vẫn blocked cho tới khi F2.1 adapter và F3.4 manifest tích hợp. Giữ thứ tự xóa vector theo manifest → CSV → object; chỉ DELETED khi mọi store xác nhận.


## Current F2.4 handoff — shared port on PR #30 / Bàn giao F2.4 hiện tại — shared port PR #30

PR #30's shared `DocumentRepository` port already declares the deletion operations: `begin_deletion`, `get_deletion_progress`, `load_deletion_context`, `delete_csv_dataset_atomic`, `record_deletion_step`, `fail_deletion`, and `complete_deletion`. The PR #30 PostgreSQL adapter does not implement these methods yet; Implementer 1 owns that adapter work.

PR #23 (`feat/rag-mvp-even-f2-4-coordinator-refresh`) is 5 ahead / 27 behind current master and diverged. Implementer 2 must create a fresh branch based on PR #30 and reapply only `deletion.py` plus its unit-test source. Replace the private `DeletionRepository` protocol with the shared `DocumentRepository` port; use fakes matching those exact methods. Do not add SQL or another repository abstraction to the coordinator.

PR #30 shared port đã khai báo các method deletion nhưng PostgreSQL adapter chưa implement; phần adapter thuộc Implementer 1. PR #23 đang diverged 5 ahead / 27 behind. Implementer 2 tạo branch mới từ PR #30, chỉ apply lại `deletion.py` và unit-test source, thay protocol `DeletionRepository` riêng bằng shared `DocumentRepository`. Coordinator chỉ dùng fake theo đúng method; không viết SQL hoặc tạo repository thứ hai.

Required sequence remains: atomic begin (authorize + DELETING + tenant acl_version bump + idempotent operation); delete vectors by exact manifest IDs; transactional CSV cleanup; delete exact object last; persist every step; complete only when all required steps succeed. Missing/incomplete manifest fails closed. No environment is available, so implement coordinator/adapter code and test source only; validation **NOT RUN / DEFERRED**.


## SA live branch reconciliation — 2026-12-22 / Đối chiếu nhánh trực tiếp của SA

PR #23 is 5 ahead / 39 behind current master `2e8ea05da31ddd689642454be1c4a23893aa5952`. Keep it draft and do not merge as-is. Implementer 2 must reapply only `deletion.py` and its unit-test source onto a fresh branch based on the shared F2.1 integration candidate, replacing its private repository protocol with the shared `DocumentRepository` port.

Implementer 1 owns the seven PostgreSQL deletion methods and production injection in PR #30. Implementer 2 owns orchestration only. Preserve atomic begin (authorization + DELETING + tenant ACL epoch + idempotent operation), exact persisted manifest-ID vector deletion, transactional CSV cleanup, exact object deletion last, durable step progress, retry/idempotency and fail-closed missing manifest. Runtime validation remains **NOT RUN / DEFERRED**.


## Current shared repository handoff — PR #33 / Bàn giao repository dùng chung hiện tại — PR #33

PR #33 is the current fresh-master I1 F2.1/F2.3 candidate containing the shared deletion lifecycle/context/CSV cleanup adapter and production wiring. PR #23 remains an I2 coordinator-only source reference; do not merge/rebase it wholesale. I2 re-applies only coordinator and test files against the PR #33 shared port, after F3.4 manifest integration is aligned. No private DeletionRepository or duplicate SQL adapter.

PR #33 là candidate F2.1/F2.3 mới từ master của I1, có shared deletion lifecycle/context/CSV cleanup adapter và production wiring. PR #23 chỉ còn là source tham chiếu coordinator của I2; không merge/rebase nguyên nhánh. I2 chỉ apply lại coordinator và test files trên shared port PR #33, sau khi F3.4 manifest integration đồng bộ. Không tạo DeletionRepository riêng hoặc SQL adapter trùng lặp.

Source/runtime acceptance remains pending. All tests, migrations, static checks, builds and CI are NOT RUN / DEFERRED.
## SA decision and live dependency handoff — 2026-12-23 / Quyết định SA và bàn giao dependency hiện tại

QA-0030 is now DECIDED on master in commit 8dc2f0adda73cc681b167e1b03e8b3675a406fd2. An authorized document-level delete covers every immutable document version, every index-version manifest, every exact versioned object key, and every document-owned CSV dataset. Old-index rollback retention applies only to ordinary re-ingestion, not explicit document deletion.

- I1 owns the trusted all-version deletion snapshot, per-resource durable progress contract, PostgreSQL adapter/schema and repository test source on PR #71. Publish exact method/type signatures and commit SHA before I2 adapts the coordinator.
- I2 owns orchestration only on PR #76 after the I1 handoff. It must not add SQL, duplicate repository interfaces, or infer missing identifiers.
- PR #76 remains Draft and must not perform destructive work from the current one-version context. Missing/incomplete snapshot fails closed.
- F2.4 remains blocked for destructive source acceptance until PR #71 exposes the complete snapshot and progress API, then #76 consumes it. End-to-end acceptance also remains gated on integrated F2.1/F3.4 dependencies.
- Validation (tests, migrations, lint, type-check, build, CI and runtime) remains NOT RUN / DEFERRED.

QA-0030 is the authoritative decision; do not create another QA for this scope.

## SA live reconciliation — 2026-12-23 08:07 +07 / Đối chiếu SA trực tiếp — 2026-12-23 08:07 +07

I1 has published the QA-0030 shared implementation candidate in Draft PR [#81](https://github.com/phanthienquoc/chat-template/pull/81), head `c3a4180f4954defc39a6229f18ac19df6f1906d4`, based on master `78d9e7222cfe81608d7e3e40e0dc70a35fd70cfd`. It introduces `DocumentDeletionSnapshot`, version/manifest/CSV resource records, per-resource progress, migration 005, a tenant-scoped snapshot and exact-resource APIs. This is source availability, not acceptance.

SA source review found two changes required before downstream acceptance:
1. `load_deletion_snapshot()` executes `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ` after `_tenant_connection()` has already executed `SELECT set_config(...)`; PostgreSQL requires isolation setup before the first statement in the transaction. Move isolation setup before tenant context initialization.
2. CSV generated-identifier digest input in snapshot enumeration and atomic cleanup uses a literal backslash-zero separator, while the established loader uses a NUL separator. Reuse the canonical loader helper/encoding so existing registry identities validate consistently.

The findings are recorded in PR #81 comment [7974428161](https://github.com/phanthienquoc/chat-template/pull/81#issuecomment-7974428161). I1 owns both fixes and regression-test source on #81; no I2-owned worker/coordinator paths may be changed.

I2 may now start a fresh F2.4 refresh from the exact #81 head, reapplying only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`. It must consume the published all-version snapshot and exact per-resource progress API, never the legacy one-version context. Exact resource ordering and method signatures are in [PR #76 SA handoff](https://github.com/phanthienquoc/chat-template/pull/76#issuecomment-7974428967). The coordinator remains Draft and source acceptance is pending I1's two fixes plus source review; end-to-end acceptance also depends on F2.1/F3.4 integration.

Tests, migrations, lint, type-check, build, CI and runtime remain **NOT RUN / DEFERRED**.

## SA live reconciliation — 2026-12-23 09:06 +07 / Đối chiếu trực tiếp của SA — 2026-12-23 09:06 +07

I1 corrected the two QA-0030 source findings in Draft PR [#83](https://github.com/phanthienquoc/chat-template/pull/83), head `392b60fbe77df43ded48f481c283ceae9dad48f5`. Source inspection confirms REPEATABLE READ is selected before the first tenant-context query and the snapshot/atomic CSV cleanup paths share the canonical NUL-separated identifier helper. SA recorded the scoped source-review closure in PR comment [#7975899662](https://github.com/phanthienquoc/chat-template/pull/83#issuecomment-7975899662). This closes the two named findings only; no full PR or runtime acceptance is implied.

PR [#82](https://github.com/phanthienquoc/chat-template/pull/82) contains the I2 coordinator and tests on exactly two I2-owned paths, but is still stacked on superseded PR #81. I2 must refresh/reapply only those two paths against corrected #83 head `392b60fbe77df43ded48f481c283ceae9dad48f5`, add tenant/document/operation mismatch and duplicate identity regression source, and preserve all shared contract/adapter/migration ownership with I1. Handoff: [#7975900221](https://github.com/phanthienquoc/chat-template/pull/82#issuecomment-7975900221).

Latest master observed is `c45accb5aaf6c0a0283393d99732fb502bca31cb`; #83 is two commits behind and two ahead with documentation-only divergence. I1 owns reconciling #83 to current master without overwriting concurrent history/docs, then publishing the exact final head. All PRs remain Draft/unmerged. Tests, migrations, lint, type-check, build, CI, runtime and cloud checks remain NOT RUN / DEFERRED.

PR #83 source findings closure is not merge authorization. QA-0030 remains the sole binding deletion-scope decision; do not create a duplicate QA.


## SA live reconciliation — 2026-12-23 10:04 +07 / Đối chiếu trực tiếp SA — 2026-12-23 10:04 +07

I1 reconciled the QA-0030 shared-storage implementation into Draft PR [#85](https://github.com/phanthienquoc/chat-template/pull/85), exact head `8aa2733ae86aa407e624806b2ee6600662650a3b`, based on `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`. Current master is `0199bd7d953243557814c325b19b353342c46223`; compare reports one commit ahead / one behind, and the master-only divergence is an automation-history update. The #85 source delta is 21 I1-owned paths. PR #83 is superseded as the integration candidate but remains open pending SA confirmation.

SA source review confirms the earlier REPEATABLE READ ordering and canonical NUL-separator fixes. Three additional QA-0030 invariants remain CHANGES REQUESTED in PR comment [#7977333077](https://github.com/phanthienquoc/chat-template/pull/85#issuecomment-7977333077):

1. A document version with no manifest row currently becomes `manifests=()` and receives no vector progress resource. QA-0030 permits an empty manifest only when durable state proves no chunks were written; absence of a row is not proof because vector upsert can precede manifest persistence. Add an explicit durable no-chunks/never-indexed state or fail closed, with regression coverage for both cases.
2. `record_deletion_resource_completed()` accepts `csv_dataset`, allowing progress to be marked complete without atomic CSV view/table/registry cleanup. Restrict the generic API to vectors/object; only `delete_csv_dataset_resource_atomic()` may complete CSV progress.
3. On immutable snapshot replay, compare persisted snapshot `doc_id` with the locked operation row's `doc_id`; reject mismatch and malformed/duplicate resource identities before returning the snapshot.

I1 owns the shared port, adapter, migration and storage tests on #85. I2 must not edit those paths. PR #82 remains stale on superseded #81 head `c3a4180f4954defc39a6229f18ac19df6f1906d4`; I2 must hold its refresh until I1 publishes a corrected exact #85 head. SA handoff: [#82 comment #7977335987](https://github.com/phanthienquoc/chat-template/pull/82#issuecomment-7977335987). I2 may continue independent F5.4 source review on #84 and scoped #79/#80 reviews meanwhile.

All execution-dependent validation remains **NOT RUN / DEFERRED**. No PR merge, migration, workflow, deployment or cloud operation is authorized.


## SA live reconciliation — 2026-12-23 11:08 +07 / Đối chiếu SA trực tiếp — 2026-12-23 11:08 +07

I1's latest QA-0030 source response is on Draft PR [#85](https://github.com/phanthienquoc/chat-template/pull/85), head `f228a60a21bdbfba67301b23f3800e86d4447708` (four source commits after `8aa2733ae86aa407e624806b2ee6600662650a3b`). SA reviewed the exact source and confirmed the three findings from comment [#7977333077](https://github.com/phanthienquoc/chat-template/pull/85#issuecomment-7977333077) are addressed at source level; follow-up [#7978881875](https://github.com/phanthienquoc/chat-template/pull/85#issuecomment-7978881875).

- Missing manifest / empty or invalid manifest: fail closed. This is the approved interim behavior because current ingestion has no durable pre-upsert marker proving that a version was never indexed, and the current processor rejects zero indexable chunks. Absence of a manifest must never be treated as an empty successful manifest. Any future support for legacy/never-indexed versions requires a separately reviewed authoritative producer/state contract; it must not weaken fail-closed deletion.
- Generic progress completion accepts only `vectors` and `object`. CSV completion is allowed only through `delete_csv_dataset_resource_atomic()`, preventing a progress-only bypass of table/view/registry cleanup.
- Snapshot replay checks the locked operation's document identity and rejects malformed/duplicate version, object, manifest, chunk and CSV resource identities.

These findings are closed at source-review level only; the entire PR and destructive workflow are not runtime-accepted. Current master is `731992a83fc8da2705d3b04a17c8d2609a0c2200`; PR #85 has a six-commit documentation-only divergence on each side from merge base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`, while the source delta remains the 21 I1-owned paths. I1 must reconcile those paths onto current master and publish the exact final head without copying stale documentation.

I2 may refresh F2.4 from exact I1 dependency head `f228a60a21bdbfba67301b23f3800e86d4447708` (or I1's newer reconciled head), reapplying only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`. SA handoff: [PR #82 comment #7978882430](https://github.com/phanthienquoc/chat-template/pull/82#issuecomment-7978882430). No shared contract, adapter, migration, Settings, app composition or worker edits by I2.

All tests, PostgreSQL integration, lint, type-check, build, migrations, CI, runtime, CDK/Helm, deployment and cloud checks remain **NOT RUN / DEFERRED**. All PRs remain Draft/unmerged; no merge authorization, force-push or production operation is implied.


## SA review update — 2026-12-23 12:09 +07:00

**Current F2.4 candidate / Ứng viên F2.4 hiện tại:** I2 opened Draft PR #86 at head `92d7a2c00cf6656933befffb98c08b15f8e3257d`, based exactly on I1 PR #85 head `f228a60a21bdbfba67301b23f3800e86d4447708`. It changes only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`; PR #82 is superseded as the active candidate but remains unmerged/open pending repository cleanup.

**Blocking source finding / Finding source cần sửa:** PR #86 accepts a manifest with an empty `chunk_ids` tuple and records vector completion. This violates the approved QA-0030 fail-closed rule and I1's source contract: no durable producer marker proves that no vector upsert ever began. SA requested changes in PR #86 comment #7980342559. I2 must reject empty manifest IDs before all external side effects and replace the permissive empty-manifest test with a fail-closed regression. No inferred never-indexed exception is allowed.

**Ownership / Phân công:** I1 retains the 21 shared contract/storage/migration/doc-service/test paths on #85 and must resolve the exact source branch ref before any safe fresh-master refresh; no guessed ref, force-push or stale docs import. I2 owns only the two #86 coordinator paths and independent reviews #84/#79/#80. I2 must not edit shared contracts, SQL, migrations or I1 paths. All PRs remain Draft/unmerged.

**Validation:** tests, PostgreSQL integration, migrations, lint, type-check, build, CI and runtime remain NOT RUN / DEFERRED.


## SA review — 2026-12-23 13:06 +07:00 / SA rà soát — 2026-12-23 13:06 +07:00

PR #86 at head `597a64289e2385abeec9fdff91c4f1cc22f8b4f3` now rejects empty manifest chunk IDs before progress lookup or any external side effect; its permissive test has been replaced by a fail-closed regression. Cross-review of I1 PR #85 head `f228a60a21bdbfba67301b23f3800e86d4447708` confirms missing manifest rows and empty/invalid manifests fail closed in the storage adapter, generic completion is restricted to vectors/object, and CSV completion is atomic. The named empty-manifest source finding is closed only at source-review level. F2.4 remains runtime-unaccepted; all tests/integration/lint/type/build/migrations/CI/runtime checks NOT RUN / DEFERRED. Both PRs remain Draft/unmerged. I1 owns shared storage/master reconciliation; I2 may continue the next independent task without touching I1 paths.

PR #86: https://github.com/phanthienquoc/chat-template/pull/86
PR #85: https://github.com/phanthienquoc/chat-template/pull/85
SA review comment: https://github.com/phanthienquoc/chat-template/pull/86#issuecomment-7981714876


## SA scheduled run 9 — 2026-12-23 14:08 +07:00 / SA rà soát lượt 9 — 2026-12-23 14:08 +07:00

- Latest default-branch commit observed: `50de58d5ae69836b8c869e820b45b02260d9a771` (history-only). PR #85 is still Draft at `f228a60a21bdbfba67301b23f3800e86d4447708`, exact head branch `feat/rag-storage-deletion-snapshot-master-refresh-20261223`, old base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`; compare with current master is 6 ahead / 21 behind, with exactly 21 I1-owned source paths. The exact branch ref is now known from live PR metadata; previous I1 uncertainty is resolved. SA handoff #7983336334 requires a new feature branch from current master and reapplication of only those 21 source paths, excluding stale docs/ledger/issue/history. No force-push.
- PR #86 remains Draft at `597a64289e2385abeec9fdff91c4f1cc22f8b4f3`, stacked on #85's `f228a60a21bdbfba67301b23f3800e86d4447708`, and contains exactly the two coordinator/test paths. The empty-manifest finding is closed at source-review level only; no runtime acceptance (SA comment #7981714876).
- I1 retains P0 shared-storage reconciliation. I2 is reassigned to independent F7.2 MCP backend work after inspecting current binding Q&A and exact branch/PR state; handoff #7983337044. No shared storage or I1 auth/OTel edits. All execution-dependent validation remains NOT RUN / DEFERRED; all PRs remain Draft/unmerged.


## SA direct intervention — 2026-12-23 17:47 +07:00 / SA trực tiếp tháo gỡ — 2026-12-23 17:47 +07:00

The repeated stale-base handoff is closed. SA verified that the master-only delta since #85's base consisted of documentation-only paths and mechanically reapplied the exact 21 previously reviewed shared-storage source paths onto current master in Draft PR #89 (`57fdaa2c88462deb9bf0a0b33cf48f113b239cfb` → `aed5a2fd1c347e02c6383a0188b50a6a0bdbf68b`). No stale documentation was imported.

SA then refreshed the existing F2.4 coordinator/test source as Draft PR #90, stacked on #89, with exactly two I2-owned paths (`services/doc-service/rag_doc_service/deletion.py`, `tests/unit/test_deletion_coordinator.py`). #89 must be source-reviewed before #90; neither is runtime-accepted or authorized to merge automatically. QA-0030 fail-closed, exact-resource and atomic CSV rules remain unchanged.

Supersession: #89 replaces #85; #90 replaces #86. Keep execution-dependent validation NOT RUN / DEFERRED. No migrations, CI, deployment or cloud operations were performed.


## SA reconciliation correction — 2026-12-23 17:54 +07:00

After the SA decision and documentation commits landed on master, both candidate branches were synchronized with the resulting latest master ancestry without force-push. Final #89 head is `382ceaf44e04101e116ee0569f07f63a7b27faf0` (base master `dd0c91cbe2e7b952126a666b66923352bd9a2994`, 21 source paths, mergeable clean). Final #90 head is `235b292ca48855e78cbf16c8b8420ca028f90003` (base exact #89 head, exactly two coordinator/test paths, mergeable). Historical #85 and #86 are closed as superseded. Both new candidates remain Draft; QA-0030 source findings are closed, but execution-dependent validation remains NOT RUN / DEFERRED.
