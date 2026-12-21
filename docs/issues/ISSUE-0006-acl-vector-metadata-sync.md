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
3. On ACL update, increment tenant `acl_version` and enqueue a metadata-sync job transactionally.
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
3. Khi cập nhật ACL, tăng `acl_version` và enqueue metadata-sync job trong transaction.
4. Đồng bộ metadata mọi chunk theo ACL authoritative.
5. Bảo đảm idempotent, retry được và giữ post-check bắt buộc.
6. Test grant trực tiếp/theo group, revoke, metadata cũ và retry lỗi.

### Ràng buộc
Không được bỏ authoritative post-check của doc-service, kể cả khi metadata sync đã ổn định.

## Implementation progress update

- Added `acl_version` to vector metadata and stamp it from the trusted ingestion event.
- Added an allowlisted `VectorStore.update_metadata` port for ACL-only metadata patches.
- Implemented Pinecone `/vectors/update` calls for known chunk IDs. Updates are ordered; a failed request raises so the job layer can retry the same idempotent patch.
- Added matching in-memory adapter behavior and tests for grant metadata, ACL version, preservation of vector/content, rejection of tenant reassignment, and Pinecone request payloads.
- These tests are authored but have not been executed.

The durable workflow is still open: chunk IDs are not yet persisted in a durable manifest, ACL changes are not yet published to a retryable metadata-sync job, and DocService does not yet orchestrate the patch. The authoritative per-document access post-check remains mandatory.

## Cập nhật tiến độ triển khai

- Đã thêm `acl_version` vào vector metadata và gắn version từ ingestion event đã xác thực.
- Đã bổ sung port `VectorStore.update_metadata`, chỉ cho phép cập nhật các trường metadata liên quan ACL.
- Đã triển khai adapter Pinecone gọi `/vectors/update` theo từng chunk ID. Nếu một request lỗi, adapter phát sinh lỗi để job có thể retry cùng patch theo cách idempotent.
- Đã bổ sung adapter in-memory và unit test cho metadata cấp quyền, ACL version, bảo toàn vector/nội dung, chặn thay đổi tenant và payload gửi Pinecone.
- Unit test đã được viết nhưng chưa chạy.

Luồng bền vững vẫn còn thiếu: chunk ID chưa được lưu trong manifest bền vững, ACL update chưa publish metadata-sync job có retry, và Doc Service chưa điều phối cập nhật metadata. Bắt buộc giữ authoritative access post-check theo từng document.
