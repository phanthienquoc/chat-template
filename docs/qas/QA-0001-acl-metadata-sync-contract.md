# QA-0001 — ACL metadata synchronization contract

- **Status:** Awaiting Solution Architect decision
- **Owner:** Solution Architect
- **Raised by:** Implementer 1
- **Related:** `ISSUE-0006-acl-vector-metadata-sync.md`, architecture §5.2 and §9.1
- **Scope:** Odd-task implementation touching ACL versioning, chunk manifest and vector metadata synchronization.

## Context

The approved architecture requires `doc-service` to remain the authoritative ACL source, stores a chunk manifest keyed by `(tenant_id, doc_id, doc_version_hash, index_version)`, increments `acl_version` on ACL changes, and synchronizes metadata for every chunk. Pinecone is eventually consistent, so the authoritative per-document post-check must remain mandatory.

The current implementation has an ACL-only `VectorStore.update_metadata` port and Pinecone adapter, and stamps `acl_version` onto vectors during ingestion. The durable manifest and retryable ACL-sync orchestration are not implemented yet.

## Questions for decision

### Q1 — ACL version scope and source of truth

**VI:** Kiến trúc mô tả `acl_version` ở cấp tenant, trong khi metadata vector được gắn theo document/event. Khi một document đổi ACL, version cần ghi vào vector là:
1. version tăng toàn tenant (mọi document trong tenant dùng chung version), hay
2. version riêng theo document, hay
3. tenant version dùng cho cache + document ACL revision dùng cho vector sync?

Đề nghị xác nhận tên field/ý nghĩa chính thức và nơi cấp version để Implementer không tạo hai nguồn version mâu thuẫn.

**EN:** The architecture describes `acl_version` at tenant scope, while vector metadata is stamped from a document/event. On a document ACL change, should vectors store (1) a tenant-wide version, (2) a per-document ACL revision, or (3) both, with separate cache and document-sync semantics? Please confirm the canonical field names, semantics and version authority.

### Q2 — Event/outbox contract and transaction boundary

**VI:** ACL update và tạo metadata-sync job phải cùng transaction. Có chấp thuận dùng transactional outbox trong PostgreSQL không? Nếu có, vui lòng xác nhận event name/schema tối thiểu (event_id, tenant_id, doc_id, doc_version_hash, index_version, acl_version, created_at) và worker nào chịu trách nhiệm publish/consume.

**EN:** ACL mutation and metadata-sync job creation must be atomic. Is a PostgreSQL transactional outbox approved? If so, please confirm the event name/minimum schema (event_id, tenant_id, doc_id, doc_version_hash, index_version, acl_version, created_at) and which worker publishes/consumes it.

### Q3 — Chunk manifest granularity and lifecycle

**VI:** Manifest đã được mô tả với key gồm tenant/document/version/index và danh sách chunk IDs. Xin xác nhận:
- Một record cho mỗi tuple key hay một record cho document/version chứa nhiều index?
- Chunk IDs được ghi sau mỗi batch upsert hay chỉ sau khi toàn bộ version index thành công?
- Khi re-index/dual-write, manifest giữ đồng thời chunk IDs của Blue và Green như thế nào?
- Khi xóa/version mới, trạng thái manifest nào được giữ để retry an toàn?

**EN:** The manifest key is described as tenant/document/version/index with a list of chunk IDs. Please confirm whether there is one row per full key or one row per document/version spanning indexes; whether IDs are persisted per upsert batch or only after the full version is indexed; how Blue/Green manifests coexist during re-index; and which manifest states are retained for safe delete/retry.

### Q4 — ACL snapshot semantics and stale-event ordering

**VI:** Khi worker xử lý event cũ sau event mới, worker nên:
1. dùng ACL snapshot có trong outbox event, hay
2. luôn đọc ACL hiện tại từ doc-service/DB rồi cập nhật vector theo version mới nhất?

Đề nghị xác nhận cách chống event out-of-order và điều kiện bỏ qua event cũ. Có cần so sánh `acl_version` trước khi gọi Pinecone không?

**EN:** If a worker receives an older event after a newer one, should it apply the ACL snapshot embedded in the outbox event or always reload the latest authoritative ACL before patching vectors? Please define out-of-order handling, stale-event suppression and whether the worker must compare `acl_version` before calling Pinecone.

### Q5 — Retry, partial failure and DLQ policy

**VI:** Pinecone adapter hiện cập nhật tuần tự từng vector ID và ném lỗi khi request thất bại. Xin xác nhận retry policy (max attempts, exponential backoff/jitter), xử lý khi một phần chunk đã cập nhật thành công, tiêu chí chuyển DLQ và cơ chế replay. Có yêu cầu giới hạn batch/concurrency cụ thể không?

**EN:** The Pinecone adapter currently updates vector IDs sequentially and raises on failure. Please confirm retry policy (maximum attempts, exponential backoff/jitter), handling of partially updated chunk sets, DLQ threshold/replay process, and any required batch/concurrency limits.

## Safe implementation defaults pending decision

- Keep the authoritative per-document ACL post-check mandatory; never trust Pinecone metadata as the final authorization decision.
- Keep vector metadata updates restricted to ACL-related fields.
- Make the sync operation idempotent and safe to repeat.
- Do not silently apply an older ACL revision over a newer one.
- Do not claim the durable sync workflow complete until manifest persistence, transactional enqueue, retry/DLQ and integration coverage exist.

## Solution Architect response / decision log

_Add decisions here with date, rationale, and any contract/schema changes. / Ghi quyết định tại đây kèm ngày, lý do và thay đổi contract/schema._
