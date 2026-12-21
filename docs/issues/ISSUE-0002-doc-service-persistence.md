# ISSUE-0002 — Document metadata persistence is still in-memory

- **Status:** Open
- **Severity:** High
- **Affected area:** F2 document service, ACL and ingestion lifecycle

## Observation

The current `DocumentService` keeps document records, ACL assignments, principal groups, job IDs and status in process memory. A process restart loses these records. The initial PostgreSQL schema exists, but a repository adapter and transactional persistence layer have not yet replaced the in-memory store.

## Required work

1. Implement Postgres repositories for documents, versions, ACL, chunk manifests and ingest jobs.
2. Persist upload registration and job publication using an outbox or another reliable transaction boundary.
3. Persist ACL changes and increment `acl_version` transactionally.
4. Implement document status and ingest-context reads from Postgres.
5. Add repository integration tests using a disposable local Postgres service and tenant-RLS assertions.

## Current safeguards

- User-provided tenant IDs are not accepted as public request context; service methods use verified `TenantContext`.
- Internal ACL and ingest-context endpoints require a service bearer token.
- Object upload completion checks declared size and SHA-256 before publishing the ingestion event.
- Pinecone retrieval applies tenant and ACL pre-filtering and an authoritative doc-service post-check.

## Impact

Do not use the in-memory document repository as a durable staging or production backend. Continue independent features while implementing the Postgres repository.


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Cao.
- **Phạm vi ảnh hưởng:** Document service, ACL và vòng đời ingestion.

### Hiện trạng
`DocumentService` hiện lưu document, ACL, nhóm principal, job ID và trạng thái trong bộ nhớ tiến trình. Restart sẽ làm mất dữ liệu. Schema PostgreSQL ban đầu đã có nhưng repository adapter và cơ chế lưu trữ giao dịch chưa thay thế in-memory store.

### Công việc cần làm
1. Viết PostgreSQL repository cho documents, versions, ACL, chunk manifests và ingest jobs.
2. Lưu đăng ký upload và publish job bằng outbox hoặc ranh giới giao dịch tin cậy.
3. Lưu thay đổi ACL và tăng `acl_version` trong cùng transaction.
4. Đọc trạng thái document và ingest context từ PostgreSQL.
5. Bổ sung integration test với PostgreSQL tạm thời và kiểm tra tenant RLS.

### Biện pháp bảo vệ hiện tại
Tenant ID không được nhận từ request công khai; internal ACL/ingest-context yêu cầu service token. Upload kiểm tra kích thước và SHA-256 trước khi enqueue. Retrieval vẫn pre-filter theo tenant/ACL và bắt buộc post-check với doc-service.

### Ảnh hưởng và hướng xử lý
Không dùng in-memory repository làm backend bền vững hoặc production. Tiếp tục các tính năng độc lập trong lúc triển khai PostgreSQL repository.


## Implementation progress / Tiến độ triển khai (2026-12-22)

### Completed in the feature branch / Đã triển khai trên feature branch
- Added document-scoped `document_acl.acl_revision` while retaining tenant-scoped `tenants.acl_version`.
- Added the `outbox_events` table with tenant RLS and a pending-delivery index; ACL mutation, both version increments, and the `document.acl.sync.requested` insert share one PostgreSQL transaction.
- Added the `DocumentRepository` port and `PostgresDocumentRepository` adapter.
- Wired production doc-service upload registration to persist document and version rows before returning the upload URL; ingest-context and status reads now use PostgreSQL, with an authoritative access check before status is returned.
- Added an incremental idempotent migration and PostgreSQL integration-test source.

### Remaining / Còn lại
- Persist ingest-job registration and complete-upload state with a reliable outbox dispatcher; SQS publication is not yet atomically dispatched from the outbox.
- Persist/resolve principal group membership for the internal ACL resolver; the current group resolver still has an in-memory compatibility path.
- Add broader PostgreSQL integration coverage for rollback, tenant isolation and retry/idempotency; run tests and CI only when explicitly authorized.
- The outbox consumer/dispatcher and ACL metadata-sync worker remain separate follow-up work. Do not mark F2.1 or ACL synchronization fully complete yet.

**Validation:** Tests and CI are NOT RUN / DEFERRED by instruction. Database migration and live PostgreSQL behavior are NOT VERIFIED.
