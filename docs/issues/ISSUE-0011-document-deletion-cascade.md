# ISSUE-0011 — Document deletion cascade lacks durable manifest and repository / Thiếu manifest bền vững và repository cho cascade delete tài liệu

- **Status / Trạng thái:** Blocked by prerequisite implementation / Bị chặn bởi implementation phụ thuộc
- **Severity / Mức độ:** High / Cao
- **Affected task / Task ảnh hưởng:** F2.4 (Implementer 2)
- **Related issues / Issue liên quan:** ISSUE-0002 (document persistence), ISSUE-0006 (ACL/vector metadata synchronization)
- **Repository:** `phanthienquoc/chat-template`

## Evidence / Bằng chứng

- `DocumentService` currently stores document records, ACL state, job IDs and statuses in process memory. Restarting the service loses the records needed to authorize and resume a deletion.
- The PostgreSQL schema defines `chunk_manifest`. Implementer 2 has now added a tenant-scoped, idempotent PostgreSQL writer and wired it after Pinecone upsert; end-to-end persistence still requires the durable document-version row from F2.1.
- The document service has no durable repository for document versions, CSV dataset registry coordination, deletion state, or transactional outbox.
- The vector store exposes delete-by-ID, but the deletion flow has no trusted persisted manifest from which to obtain the exact chunk IDs.
- The object store can delete an object, but deleting only S3 while leaving Pinecone/CSV SQL data would create an inconsistent and potentially unsafe partial deletion.

- `DocumentService` hiện lưu document record, ACL, job ID và status trong bộ nhớ tiến trình. Khi service restart, các record cần để xác thực và tiếp tục xóa sẽ mất.
- PostgreSQL schema đã có bảng `chunk_manifest`. Implementer 2 đã bổ sung writer PostgreSQL theo tenant, upsert idempotent và nối sau Pinecone upsert; persistence end-to-end vẫn cần document-version row bền vững từ F2.1.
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

F3.4 manifest writer is now implemented in the ingest-worker branch, but F2.4 remains blocked until F2.1 durable document/version/job repositories land and F3.4 is merged and validated. Continue independent tasks; do not substitute an in-memory-only cascade.

F3.4 manifest writer đã được implement trên branch ingest-worker, nhưng F2.4 vẫn blocked đến khi F2.1 durable document/version/job repository được merge và F3.4 được merge/validate. Tiếp tục task độc lập; không thay bằng cascade chỉ chạy trong memory.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §§2–4.

- **Implementer 2 owns F2.4**, but the task has two explicit prerequisites: Implementer 1 must land F2.1 durable document/version/ACL/job repository; Implementer 2 must land F3.4 durable chunk-manifest persistence before document status becomes INDEXED.
- Implementer 2 can proceed now with coordinator/state-machine logic against the shared repository interface and fake adapters. Do not duplicate the F2.1 repository and do not implement a partial S3-only delete.
- First transaction: authorize, set DELETING, increment tenant acl_version and persist deletion operation. Then delete vectors by manifest IDs, delete CSV dataset objects/registry by server-generated identifiers, delete exact S3 object/version, and set DELETED only after every required step succeeds.
- Keep manifest and per-step progress on failure; retries must be idempotent. Missing manifest fails closed and requires reconciliation.
- F2.4 remains blocked for end-to-end acceptance until F2.1 + F3.4 are merged. Independent even tasks remain unblocked.
