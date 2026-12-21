# ISSUE-0007 — Active index pointer is not yet persisted per tenant

- **Status:** Open
- **Severity:** Medium
- **Affected area:** F5 retrieval and index version management

## Observation

The query service filters Pinecone records by `index_version` and includes the active index in cache keys. The current runnable query entrypoint reads `ACTIVE_INDEX` from environment configuration, while doc-service ingest context currently assigns `v1`. The approved design requires the active index/version pointer to be stored in Postgres per tenant.

## Required work

1. Add repository methods to read and atomically update tenant `active_index`.
2. Resolve the active index from the authenticated tenant on every query request (with a bounded cache).
3. Pass the same resolved version to ingestion context and Pinecone metadata.
4. Add tests for tenant-specific active indexes, cache invalidation and cutover consistency.


## Bản tiếng Việt

- **Trạng thái:** Đang mở — đã triển khai một phần, chưa đủ điều kiện đóng issue.
- **Mức độ:** Trung bình.
- **Phạm vi ảnh hưởng:** Retrieval và quản lý phiên bản index.

### Hiện trạng
Query service trước đây đọc `ACTIVE_INDEX` từ environment, còn ingest context gán cố định `v1`. Thiết kế yêu cầu active index được lưu theo từng tenant trong PostgreSQL.

### Tiến độ triển khai
- Đã thêm `TenantConfigStore` port và PostgreSQL adapter đọc `tenants.active_index` trong read-only transaction, đặt tenant context và chuyển sang role `rag_readonly`.
- Query service resolve active index theo tenant đã xác thực trên mỗi request; giá trị này được truyền vào retrieval, kết quả trả về và cache key.
- Doc-service ingest context resolve cùng active index theo tenant để metadata vector khi ingest và truy vấn dùng cùng phiên bản.
- Đã bổ sung unit tests cho tenant-specific index và trường hợp thiếu active index. Chưa chạy test.

### Phần còn thiếu
1. Tenant row phải được tạo/duy trì bằng luồng persistence bền vững; hiện document service vẫn còn in-memory nên ISSUE-0002 là dependency.
2. Bổ sung PostgreSQL integration tests cho RLS, tenant isolation và đổi active index.
3. Xác minh cutover nhất quán giữa ingest/query sau khi tenant persistence hoàn thành.
4. Chỉ đóng issue và xóa file khi toàn bộ các tiêu chí trên đã được xác minh.
