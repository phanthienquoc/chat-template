# ISSUE-0006 — Synchronize document ACL changes into vector metadata

- **Status:** Open
- **Severity:** High
- **Affected area:** F1 ACL, F2 document service, F5 retrieval

## Observation

Retrieval uses tenant and ACL metadata pre-filters in Pinecone, followed by an authoritative doc-service per-document access check. The post-check prevents unauthorized chunks from reaching the LLM or client even if Pinecone metadata is stale.

However, when a document is shared with a new user/group, the Pinecone pre-filter may still exclude it until its metadata is synchronized. Revocations remain fail-closed because the authoritative post-check denies access, but grants can be delayed or unavailable until synchronization.

## Required work

1. Persist chunk IDs in the document chunk manifest.
2. Add a vector-store metadata update port and Pinecone implementation.
3. On ACL update, increment tenant `acl_version` and document `acl_revision`, then enqueue `document.acl.sync.requested` through the PostgreSQL transactional outbox.
4. Update all chunks for the document from the authoritative ACL record.
5. Make synchronization idempotent and retryable; keep post-check mandatory.
6. Add tests for direct-user/group grants, revocation, stale metadata and retry failure.

## Guardrail

Never remove the authoritative doc-service post-check, even after metadata synchronization is reliable.


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Cao.
- **Phạm vi ảnh hưởng:** ACL, document service và retrieval.

### Hiện trạng
Retrieval đã pre-filter metadata tenant/ACL trong Pinecone và post-check quyền truy cập từng document qua doc-service. Post-check ngăn chunk trái phép tới LLM/client kể cả khi metadata Pinecone cũ.

Tuy nhiên, khi chia sẻ document cho user/group mới, pre-filter có thể chưa tìm thấy document cho tới khi metadata được đồng bộ. Thu hồi quyền vẫn fail-closed nhờ post-check; cấp quyền mới có thể bị chậm.

### Công việc cần làm
1. Lưu chunk IDs trong document chunk manifest.
2. Thêm vector-store metadata update port và Pinecone adapter.
3. Khi cập nhật ACL, tăng `acl_version` cấp tenant và `acl_revision` cấp document, sau đó enqueue `document.acl.sync.requested` qua PostgreSQL transactional outbox.
4. Đồng bộ metadata mọi chunk theo ACL authoritative.
5. Bảo đảm idempotent, retry được và giữ post-check bắt buộc.
6. Test grant trực tiếp/theo group, revoke, metadata cũ và retry lỗi.

### Ràng buộc
Không được bỏ authoritative post-check của doc-service, kể cả khi metadata sync đã ổn định.

## Implementation progress update

- The earlier `acl_version` vector field is superseded by SA decision QA-0001: vector metadata uses document-scoped `acl_revision`; tenant `acl_version` remains the cache epoch.
- Added an allowlisted `VectorStore.update_metadata` port for ACL-only metadata patches.
- Implemented Pinecone `/vectors/update` calls for known chunk IDs. Updates are ordered; a failed request raises so the job layer can retry the same idempotent patch.
- Added matching in-memory adapter behavior and tests for grant metadata, ACL version, preservation of vector/content, rejection of tenant reassignment, and Pinecone request payloads.
- These tests are authored but have not been executed.

The durable workflow is still open: chunk IDs are not yet persisted in a durable manifest, ACL changes are not yet published to a retryable metadata-sync job, and DocService does not yet orchestrate the patch. The authoritative per-document access post-check remains mandatory.

## Cập nhật tiến độ triển khai

- Field vector `acl_version` trước đây được thay theo quyết định QA-0001 của SA: metadata vector dùng `acl_revision` cấp document; `acl_version` cấp tenant chỉ giữ vai trò cache epoch.
- Đã bổ sung port `VectorStore.update_metadata`, chỉ cho phép cập nhật các trường metadata liên quan ACL.
- Đã triển khai adapter Pinecone gọi `/vectors/update` theo từng chunk ID. Nếu một request lỗi, adapter phát sinh lỗi để job có thể retry cùng patch theo cách idempotent.
- Đã bổ sung adapter in-memory và unit test cho metadata cấp quyền, ACL version, bảo toàn vector/nội dung, chặn thay đổi tenant và payload gửi Pinecone.
- Unit test đã được viết nhưng chưa chạy.

Luồng bền vững vẫn còn thiếu: chunk ID chưa được lưu trong manifest bền vững, ACL update chưa publish metadata-sync job có retry, và Doc Service chưa điều phối cập nhật metadata. Bắt buộc giữ authoritative access post-check theo từng document.


## SA decision alignment and implementation progress / Cập nhật theo quyết định SA và tiến độ

- **QA-0001:** `tenants.acl_version` remains tenant-scoped; `document_acl.acl_revision` is the vector metadata revision. The PostgreSQL ACL mutation, both increments and `document.acl.sync.requested` outbox insert are one transaction.
- The feature branch now contains the repository port, PostgreSQL adapter, RLS-protected outbox schema, and production doc-service wiring for durable document/version registration and trusted ingest-context reads.
- Ingestion now stamps `context.acl_revision`; Pinecone and in-memory metadata patch allowlists use `acl_revision`, not `acl_version`.
- The authoritative doc-service ACL check remains in the status/access path.

- **QA-0001:** `tenants.acl_version` vẫn ở cấp tenant; `document_acl.acl_revision` là revision gắn vào metadata vector. Transaction cập nhật ACL, tăng cả hai version và insert outbox `document.acl.sync.requested` được commit/rollback cùng nhau.
- Feature branch đã có repository port, PostgreSQL adapter, schema outbox có RLS và wiring production doc-service để lưu document/version bền vững, đọc ingest context từ nguồn tin cậy.
- Ingestion hiện gắn `context.acl_revision`; allowlist metadata patch của Pinecone và in-memory dùng `acl_revision`, không dùng `acl_version`.
- Giữ authoritative ACL check của doc-service trong luồng status/access.

**Still pending / Còn pending:** outbox dispatcher and ACL-sync consumer, manifest-backed vector patching, durable principal-group membership, ingest-job lifecycle/outbox integration, broader DB integration coverage, and runtime validation. Tests/CI remain NOT RUN / DEFERRED by instruction.
