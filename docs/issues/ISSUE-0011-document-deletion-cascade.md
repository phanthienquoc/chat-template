# ISSUE-0011 — Document deletion cascade lacks durable manifest and repository / Thiếu manifest bền vững và repository cho cascade delete tài liệu

- **Status / Trạng thái:** Blocked by prerequisite implementation / Bị chặn bởi implementation phụ thuộc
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

## F2.4 shared-port coordinator implementation — 2026-12-23 / Triển khai coordinator theo shared port — 2026-12-23

Implementer 2 added a fresh coordinator source slice on `feat/rag-f2-4-coordinator-port-20261223`, based on the published shared-port handoff PR #67. The coordinator now consumes `TenantContext` and the canonical `DocumentRepository` methods (`begin_deletion`, `load_deletion_context`, `record_deletion_step`, `delete_csv_dataset_atomic`, `fail_deletion`, `complete_deletion)); it does not define a private repository protocol or add SQL.

- Atomic authorization + DELETING + tenant ACL epoch + tenant/doc-bound idempotency remain the responsibility of `begin_deletion`.
- Trusted context is validated against the authenticated tenant/document; missing, empty or duplicate manifest IDs fail closed before destructive side effects.
- Vectors are deleted only by exact persisted manifest IDs; CSV cleanup is delegated to the adapter's atomic method; exact object deletion is last.
- Durable progress gates retries; already completed steps are skipped; provider failures record only the exception class (not provider payloads/secrets) and leave the operation retryable.
- Unit-test source covers PDF/CSV ordering, missing/duplicate manifests, tenant mismatch, partial retry, CSV failure, object-progress failure and already-deleted replay.

This is coordinator/source progress only. F2.4 end-to-end acceptance remains blocked until the shared PostgreSQL adapter and durable F3.4 manifest path are integrated and source-reviewed. HTTP endpoint/production wiring is intentionally not added while the current DocumentService production composition remains in-memory and the dependency chain is unmerged.

Validation: `uv run pytest tests/unit/test_deletion_coordinator.py`, full `uv run pytest`, `uv run --all-packages ruff check .`, and `uv run --all-packages mypy packages services jobs` are **NOT RUN / DEFERRED**. No CI, migration, runtime, deployment or cloud operation was performed.

Implementer 2 đã thêm coordinator trên nhánh mới `feat/rag-f2-4-coordinator-port-20261223`, dựa trên shared-port handoff PR #67. Coordinator dùng `TenantContext` và các method chuẩn của `DocumentRepository`; không tạo protocol repository riêng và không thêm SQL.

- `begin_deletion` chịu trách nhiệm transaction nguyên tử: authorize + DELETING + tăng ACL epoch + idempotency theo tenant/document.
- Validate context từ repository theo tenant/document đã xác thực; manifest thiếu/rỗng/trùng ID phải fail-closed trước side effect.
- Chỉ xóa vector bằng exact manifest IDs; CSV cleanup giao cho adapter thực hiện atomic; xóa đúng object sau cùng.
- Durable progress điều khiển retry; bỏ qua step đã hoàn tất; khi lỗi chỉ ghi tên exception class, không ghi payload/secret.
- Unit-test source bao phủ thứ tự PDF/CSV, manifest lỗi, tenant mismatch, retry từng phần, CSV failure, lỗi lưu progress object và replay DELETED.

Đây mới là coordinator/source progress. F2.4 end-to-end vẫn blocked cho đến khi shared PostgreSQL adapter và F3.4 durable manifest được tích hợp và review. Chưa thêm HTTP endpoint/production wiring vì composition hiện tại của DocumentService vẫn in-memory và dependency chain chưa merge.

Validation: `uv run pytest tests/unit/test_deletion_coordinator.py`, full `uv run pytest`, `uv run --all-packages ruff check .`, và `uv run --all-packages mypy packages services jobs` đều **NOT RUN / DEFERRED**. Không chạy CI, migration, runtime, deployment hoặc cloud operation.
