# ISSUE-0003 — CSV relational dataset loading and query wiring incomplete

- **Status:** Open
- **Severity:** High
- **Affected area:** F4 CSV ingest, F6 Text-to-SQL, query-api

## Observation

CSV schema validation, PII-excluding row serialization, vector embedding and citation metadata are implemented. The analytical SQL handler and AST guard are also implemented. However, the ingestion pipeline does not yet load CSV rows into tenant-scoped PostgreSQL dataset tables, register dataset metadata, or provide a durable dataset-access resolver. The query-api entrypoint currently wires semantic RAG only; analytical queries return 501 until a handler is injected.

## Required work

1. Implement safe dataset table creation/loading from validated `CsvSchema` definitions.
2. Add tenant-scoped dataset registry and access metadata.
3. Create masked views and enforce RLS / read-only role permissions.
4. Implement a dataset resolver that returns only datasets accessible to the verified principal.
5. Wire `CsvAnalyticsHandler` into query-api.
6. Add SQL-store integration tests for tenant isolation, PII masking, statement timeout, SQL injection and dataset ACL.

## Guardrails

Never accept physical table names directly from a client. Resolve them server-side from accessible dataset metadata, then enforce the SQL AST allowlist again at the database adapter.


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Cao.
- **Phạm vi ảnh hưởng:** CSV ingest, Text-to-SQL và query-api.

### Hiện trạng
Đã có kiểm tra schema CSV, loại PII khỏi nội dung serialize, embedding và metadata citation. Analytical SQL handler và AST guard cũng đã có. Tuy nhiên, pipeline chưa nạp các dòng CSV vào bảng PostgreSQL theo tenant, chưa đăng ký dataset metadata hoặc resolver quyền truy cập bền vững. Entrypoint query-api mới chỉ nối semantic RAG; truy vấn phân tích vẫn trả 501 khi chưa inject handler.

### Công việc cần làm
1. Tạo/nạp bảng dataset an toàn theo `CsvSchema` đã xác thực.
2. Thêm dataset registry và metadata quyền truy cập theo tenant.
3. Tạo masked views và thực thi RLS/read-only role.
4. Viết resolver chỉ trả dataset mà principal đã xác thực được phép truy cập.
5. Nối `CsvAnalyticsHandler` vào query-api.
6. Thêm integration test về tenant isolation, PII masking, timeout, SQL injection và dataset ACL.

### Ràng buộc
Không nhận tên bảng vật lý từ client. Server phải tự resolve từ metadata dataset được phép truy cập và database adapter phải kiểm tra AST allowlist lần nữa.
