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
