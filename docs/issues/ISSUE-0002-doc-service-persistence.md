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
