# ISSUE-0011 — Document deletion cascade lacks durable manifest and repository / Thiếu manifest bền vững và repository cho cascade delete tài liệu

- **Status / Trạng thái:** Blocked by prerequisite implementation / Bị chặn bởi implementation phụ thuộc
- **Severity / Mức độ:** High / Cao
- **Affected task / Task ảnh hưởng:** F2.4 (Implementer 2)
- **Related issues / Issue liên quan:** ISSUE-0002 (document persistence), ISSUE-0006 (ACL/vector metadata synchronization)
- **Repository:** `phanthienquoc/chat-template`

## Evidence / Bằng chứng

- `DocumentService` currently stores document records, ACL state, job IDs and statuses in process memory. Restarting the service loses the records needed to authorize and resume a deletion.
- The PostgreSQL schema defines `chunk_manifest`. PR #18 adds a tenant-scoped idempotent writer after Pinecone upsert on `feat/rag-mvp-even-f3-4-manifest`; it is still open and requires the durable document-version row from F2.1.
- The document service has no durable repository for document versions, CSV dataset registry coordination, deletion state, or transactional outbox.
- The vector store exposes delete-by-ID, but the deletion flow has no trusted persisted manifest from which to obtain the exact chunk IDs.
- The object store can delete an object, but deleting only S3 while leaving Pinecone/CSV SQL data would create an inconsistent and potentially unsafe partial deletion.

- `DocumentService` hiện lưu document record, ACL, job ID và status trong bộ nhớ tiến trình. Khi service restart, các record cần để xác thực và tiếp tục xóa sẽ mất.
- PostgreSQL schema đã có bảng `chunk_manifest`. PR #18 bổ sung writer idempotent theo tenant sau Pinecone upsert trên branch `feat/rag-mvp-even-f3-4-manifest`; PR vẫn mở và cần document-version row bền vững từ F2.1.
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

F2.4 remains blocked for end-to-end acceptance. Implementer 2 has added a repository-port-driven deletion coordinator and fake-adapter tests on `feat/rag-mvp-even-f2-4-coordinator`; it fails closed on missing manifests, deletes vectors by exact IDs, preserves step progress for retries, and delays S3 deletion until vector/CSV cleanup succeeds. Production use remains gated on the F2.1 durable repository adapter and merged/validated F3.4 manifest writer.

F2.4 vẫn blocked cho nghiệm thu end-to-end. Implementer 2 đã bổ sung deletion coordinator dựa trên repository port và fake-adapter tests trên branch `feat/rag-mvp-even-f2-4-coordinator`; coordinator fail-closed khi thiếu manifest, chỉ xóa vector theo ID chính xác, giữ tiến độ từng bước để retry và chỉ xóa S3 sau khi vector/CSV cleanup thành công. Chỉ được dùng production sau khi có F2.1 durable repository adapter và F3.4 manifest writer được merge/validate.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §§2–4.

- **Implementer 2 owns F2.4**, but the task has two explicit prerequisites: Implementer 1 must land F2.1 durable document/version/ACL/job repository; Implementer 2 must land F3.4 durable chunk-manifest persistence before document status becomes INDEXED.
- Implementer 2 has added coordinator/state-machine logic against a local repository protocol and fake adapters in `services/doc-service/rag_doc_service/deletion.py`; `services/doc-service/tests/test_deletion.py` covers exact-ID deletion, CSV identifiers, missing-manifest fail-closed, partial retry, and CSV failure ordering. This is orchestration only: the durable repository adapter must implement the protocol and transaction guarantees before wiring it into the HTTP service.
- First transaction: authorize, set DELETING, increment tenant acl_version and persist deletion operation. Then delete vectors by manifest IDs, delete CSV dataset objects/registry by server-generated identifiers, delete exact S3 object/version, and set DELETED only after every required step succeeds.
- Keep manifest and per-step progress on failure; retries must be idempotent. Missing manifest fails closed and requires reconciliation.
- F2.4 remains blocked for end-to-end acceptance until F2.1 + F3.4 are merged. Independent even tasks remain unblocked.
