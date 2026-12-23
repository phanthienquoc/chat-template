# QA-0001 — ACL metadata synchronization contract

- **Status:** DECISIONS RECORDED — Implementer 1 may proceed / ĐÃ CHỐT QUYẾT ĐỊNH — Implementer 1 được tiếp tục
- **Owner:** Solution Architect
- **Raised by:** Implementer 1
- **Related:** `ISSUE-0006-acl-vector-metadata-sync.md`, `ADR-0001-unblock-contracts.md`
- **Date:** 2026-12-22

## Context / Bối cảnh

The architecture requires doc-service/PostgreSQL to remain the authoritative ACL source, durable manifests keyed by tenant/document/version/index, transactional ACL mutation + outbox enqueue, idempotent vector metadata sync, and mandatory authoritative ACL post-checks.

Kiến trúc yêu cầu doc-service/PostgreSQL là nguồn ACL chuẩn; manifest bền vững theo tenant/document/version/index; cập nhật ACL và enqueue outbox cùng transaction; đồng bộ vector idempotent; và luôn giữ bước kiểm tra ACL cuối cùng từ nguồn authoritative.

## Solution Architect decisions / Quyết định của Solution Architect

### Q1 — ACL version scope and source of truth / Phạm vi version ACL và nguồn chuẩn

**Decision / Quyết định:** Keep `tenants.acl_version` as a tenant-wide monotonically increasing epoch for cache invalidation and broad authorization-context invalidation. Add/use a separate per-document `document_acl.acl_revision` (monotonically increasing for that document) as the revision stamped on vector metadata and ACL-sync events. Do not overload one field for both meanings.

Giữ `tenants.acl_version` là epoch tăng đơn điệu ở cấp tenant để invalidate cache và authorization context. Bổ sung/sử dụng `document_acl.acl_revision` riêng theo document, tăng đơn điệu cho từng tài liệu, làm revision gắn vào vector metadata và ACL-sync event. Không dùng một field cho cả hai mục đích.

**Implementation:** Increment both values atomically in the ACL mutation transaction. Vector metadata field is `acl_revision`; tenant cache key/version uses `acl_version`. PostgreSQL is the sole version authority.

**Triển khai:** Tăng cả hai giá trị nguyên tử trong transaction cập nhật ACL. Vector metadata dùng `acl_revision`; cache tenant dùng `acl_version`. PostgreSQL là nguồn cấp version duy nhất.

### Q2 — Event/outbox contract and transaction boundary / Outbox và ranh giới transaction

**Decision / Quyết định:** Approved PostgreSQL transactional outbox. ACL row mutation, document revision increment, tenant epoch increment, and outbox insert must commit or roll back together.

Chấp thuận transactional outbox trên PostgreSQL. Thay đổi ACL, tăng document revision, tăng tenant epoch và insert outbox phải commit/rollback cùng nhau.

**Canonical event:** `document.acl.sync.requested`.

**Minimum payload / Payload tối thiểu:**
- `event_id` (stable unique ID), `tenant_id`, `doc_id`
- `doc_version_hash`, `index_version`
- `acl_revision` (document revision), `tenant_acl_version` (tenant epoch)
- `created_at`

Include the ACL snapshot only as an optimization; it is never authoritative. The dispatcher publishes undelivered outbox rows to SQS and marks delivery after successful publish. A dedicated ACL metadata-sync consumer reloads current ACL from PostgreSQL and patches Pinecone metadata. Do not claim DB+SQS atomicity.

Có thể đính kèm ACL snapshot để tối ưu nhưng snapshot không phải nguồn chuẩn. Dispatcher publish outbox chưa gửi sang SQS và chỉ đánh dấu delivered sau khi publish thành công. ACL metadata-sync consumer phải đọc ACL hiện tại từ PostgreSQL rồi patch Pinecone. Không tuyên bố DB+SQS atomic.

### Q3 — Chunk manifest granularity and lifecycle / Granularity và vòng đời manifest

**Decision / Quyết định:**
- One manifest row per full key `(tenant_id, doc_id, doc_version_hash, index_version)`.
- Store the complete deterministic chunk-ID set for that key only after all vector upsert batches for that version/index succeed. Do not publish a partial manifest as complete.
- Blue and Green indexes have separate rows because `index_version` is part of the key.
- Keep manifests available through re-indexing and deletion. Do not remove a manifest until the deletion operation is terminal and all required stores confirm completion; retain operation/audit state per retention policy.
- If a crash occurs after vector upsert but before manifest commit, retry the deterministic upsert and then write the complete manifest.

Mỗi full key có một manifest row. Chỉ lưu toàn bộ deterministic chunk IDs sau khi tất cả batch upsert vector của version/index thành công; không coi manifest một phần là hoàn tất. Blue/Green có row riêng nhờ `index_version`. Giữ manifest trong quá trình re-index và deletion; chỉ dọn khi deletion operation kết thúc và mọi store xác nhận. Nếu crash sau upsert nhưng trước commit manifest, retry deterministic upsert rồi ghi manifest đầy đủ.

### Q4 — ACL snapshot semantics and stale-event ordering / Snapshot ACL và event cũ

**Decision / Quyết định:** The event is a wake-up/version hint, not an authoritative ACL snapshot. The consumer must reload the latest ACL and current `acl_revision` from PostgreSQL before applying metadata. If the event revision is stale, process the latest DB state (or safely coalesce it); never apply the stale snapshot. Serialize sync per tenant/document or use an equivalent lease/monotonic guard so an older worker cannot overwrite a newer revision. Re-check the current revision after a patch and enqueue/retry if it advanced during the operation. The authoritative per-document ACL post-check remains mandatory regardless of vector metadata.

Event chỉ là tín hiệu/version hint, không phải ACL snapshot authoritative. Consumer phải đọc ACL và `acl_revision` mới nhất từ PostgreSQL trước khi patch. Nếu event cũ, xử lý/coalesce theo trạng thái DB mới nhất; tuyệt đối không áp dụng snapshot cũ. Serialize theo tenant/document hoặc dùng lease/monotonic guard để worker cũ không ghi đè revision mới. Kiểm tra lại revision sau patch và enqueue/retry nếu revision đã tăng trong lúc xử lý. Bước ACL post-check authoritative luôn bắt buộc.

### Q5 — Retry, partial failure and DLQ / Retry, lỗi một phần và DLQ

**Decision / Quyết định:** Make the sync idempotent and retry the full current ACL state, not only the failed subset. Use bounded batches (maximum 100 vector IDs per provider request initially) and bounded concurrency (4 requests per document/worker), configurable. Retry transient network/429/5xx failures with exponential backoff + jitter (1s base, cap 60s); do not retry permanent validation/authorization errors without intervention. Let SQS redrive policy own terminal DLQ routing; configure `maxReceiveCount=5` initially, alert on DLQ growth, and require an audited replay action. Partial success is safe because applying the same latest metadata repeatedly is idempotent. Never mark an event complete until every manifest chunk ID is confirmed updated.

Đồng bộ idempotent và retry toàn bộ ACL state mới nhất, không chỉ subset lỗi. Batch ban đầu tối đa 100 vector ID/request, concurrency tối đa 4 request/document/worker và cho phép cấu hình. Lỗi transient network/429/5xx retry exponential backoff + jitter (base 1 giây, cap 60 giây); lỗi validation/authorization permanent không tự retry vô hạn. SQS redrive quản lý DLQ, cấu hình ban đầu `maxReceiveCount=5`, cảnh báo khi DLQ tăng và replay phải có audit. Partial success an toàn vì patch cùng metadata mới nhất nhiều lần là idempotent. Chỉ hoàn tất event khi mọi chunk ID trong manifest đã được xác nhận cập nhật.

## Required implementation handoff / Bàn giao triển khai bắt buộc

1. Implementer 1: implement PostgreSQL document repository + ACL mutation transaction and repository port; add `acl_revision` to the document ACL persistence model/migration.
2. Implementer 2: consume the shared repository/outbox contract; do not create a second ACL/version authority.
3. Preserve authoritative ACL post-checks. Pinecone metadata is an optimization only.
4. Add tests as source artifacts, but do not run unit tests/CI under the current instruction. Record validation as NOT RUN / DEFERRED.

1. Implementer 1 triển khai repository PostgreSQL + transaction cập nhật ACL và repository port; bổ sung `acl_revision` vào model/migration ACL.
2. Implementer 2 dùng chung repository/outbox contract; không tạo nguồn ACL/version thứ hai.
3. Giữ authoritative ACL post-check; metadata Pinecone chỉ là tối ưu.
4. Bổ sung test artifacts nhưng không chạy unit test/CI theo chỉ thị hiện tại. Ghi validation NOT RUN / DEFERRED.

## Validation / Xác minh

- Architecture decisions: RECORDED.
- Runtime, database migration and provider behavior: NOT RUN / NOT VERIFIED.
- Unit tests and GitHub Actions: NOT RUN / DEFERRED by instruction.
