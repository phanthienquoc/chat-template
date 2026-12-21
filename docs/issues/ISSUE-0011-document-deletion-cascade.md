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


## Implementer 2 refresh — 2026-12-22 / Cập nhật refresh Implementer 2 — 2026-12-22

- Rebased the coordinator logically by creating a fresh dedicated branch from current master and reapplying only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`; the older PR #20 remains stacked on PR #18 and was not merged or force-pushed.
- Expanded unit coverage for already-DELETED idempotency, blank request identity, duplicate manifest IDs, missing CSV identifiers, and unsupported operation states. Tests remain **NOT RUN / DEFERRED**.
- F2.4 remains blocked for production/end-to-end acceptance: F2.1 durable repository and F3.4 durable manifest integration are still required. No production adapter, HTTP route, destructive operation, migration or deployment was added.
- Next action: integrate this coordinator with the F2.1 repository adapter only after Implementer 1 lands the approved repository port; keep exact manifest-ID deletion and per-step transactional progress.

- Đã refresh coordinator bằng branch mới từ master hiện tại và chỉ apply lại `services/doc-service/rag_doc_service/deletion.py` cùng `tests/unit/test_deletion_coordinator.py`; PR #20 cũ vẫn xếp lớp trên PR #18, không merge và không force-push.
- Mở rộng unit tests cho operation đã DELETED, request identity rỗng, manifest ID trùng, thiếu CSV identifier và operation state không hỗ trợ. Tests vẫn **NOT RUN / DEFERRED**.
- F2.4 vẫn blocked cho nghiệm thu production/end-to-end: vẫn cần F2.1 durable repository và F3.4 manifest integration. Không thêm production adapter, HTTP route, thao tác destructive, migration hoặc deployment.
- Bước tiếp theo: tích hợp coordinator với F2.1 repository adapter sau khi Implementer 1 đưa repository port đã duyệt lên master; giữ nguyên xóa theo exact manifest ID và progress theo transaction.
