# ISSUE-0012 — ACL metadata synchronization worker / Worker đồng bộ metadata ACL

- **Status / Trạng thái:** Partial code on draft PR #25; must be refreshed onto PR #30 shared contract / Code một phần trên PR #25 draft; cần apply lại theo shared contract PR #30.
- **Affected task / Task ảnh hưởng:** F2.2 — Implementer 2 (even task ID).
- **Dependencies / Phụ thuộc:** Shared F2.1 repository/outbox/ACL lease methods on PR #30; F3.4 durable manifest writer.
- **Current branch / Nhánh hiện tại:** `feat/rag-mvp-even-f2-2-acl-sync` (14 ahead / 27 behind master at 2026-12-22 review; stacked on superseded port-only branch).

## Implementation present / Implementation hiện có

- Idempotent processor accepts only `document.acl.sync.requested` outbox records.
- Reloads authoritative document ACL and exact chunk IDs from the version/index manifest; updates Pinecone metadata with bounded batches (maximum 100 IDs) and concurrency (maximum 4).
- Fails closed for missing manifests, duplicate/empty IDs, tenant mismatch and malformed events.
- Adds Pinecone `/vectors/update` support and unit-test source for tenant binding, manifest exactness, metadata, malformed events, revision races and bounds.

- Processor idempotent, chỉ nhận outbox event `document.acl.sync.requested`.
- Đọc lại ACL authoritative và đúng chunk ID từ manifest theo version/index; cập nhật Pinecone với batch tối đa 100 ID và concurrency tối đa 4.
- Fail-closed khi thiếu manifest, ID trùng/rỗng, tenant mismatch hoặc event sai định dạng.
- Bổ sung Pinecone `/vectors/update` và unit-test source cho tenant binding, manifest, metadata, event lỗi, revision race và giới hạn batch.

## Required refresh and implementation / Yêu cầu refresh và triển khai

PR #25 currently includes stale copies of the F2.1 port/migration and is based on a superseded F2.1 branch. Create a fresh branch from PR #30 head and reapply only F2.2-owned paths: Pinecone metadata updater, ACL processor, F2.2 tests and this issue. Do not copy the shared repository port, migration 003, F2.1 adapter or F2.1 test files.

PR #25 hiện chứa bản sao cũ của F2.1 port/migration và dựa trên branch F2.1 đã superseded. Tạo branch mới từ head PR #30 và chỉ apply lại file thuộc F2.2: Pinecone metadata updater, ACL processor, test F2.2 và issue này. Không copy repository port, migration 003, adapter F2.1 hoặc test F2.1.

Use the methods already present in the PR #30 shared port/adapter: `update_acl`, `claim_outbox`, `mark_outbox_delivered`, `release_outbox`, `acquire_acl_sync_lease`, `renew_acl_sync_lease`, `validate_acl_sync_lease`, `release_acl_sync_lease`, and manifest read methods. Keep ACL update + per-document `acl_revision` + tenant `acl_version` + outbox event atomic in PostgreSQL (owned by I1).

Dùng các method đã có trong shared port/adapter PR #30. Giữ ACL update + `acl_revision` theo document + `acl_version` theo tenant + outbox event trong cùng transaction PostgreSQL (I1 sở hữu).

Follow [QA-0006](../qas/QA-0006-f2-2-distributed-lease-consistency.md):
1. Acquire tenant/document lease and retain owner + fencing token.
2. Validate lease and reload latest ACL revision before every bounded batch.
3. Patch only exact persisted manifest IDs.
4. Re-read lease and revision after each batch. If either changed, stop, do not ack the old event, and reconcile from latest authoritative ACL.
5. Ack only when all manifest IDs are updated to a stable revision.
6. Keep authoritative doc-service ACL post-check mandatory. PostgreSQL lease is a cooperative ordering guard, not Pinecone CAS; an already in-flight stale request may finish.

Theo QA-0006: acquire lease tenant/document; validate và đọc ACL revision mới nhất trước từng batch; chỉ patch manifest ID đã persist; đọc lại lease/revision sau từng batch; nếu thay đổi thì dừng, không ack event cũ và reconcile theo ACL mới nhất; chỉ ack khi đủ ID và revision ổn định. Authoritative ACL post-check luôn bắt buộc. Lease PostgreSQL là guard thứ tự hợp tác, không phải Pinecone CAS; request cũ đang chạy có thể hoàn tất.

## Acceptance and validation / Nghiệm thu và validation

- Production outbox dispatcher/consumer wiring must use the shared repository and tenant-scoped lease.
- Retry/reconciliation must be idempotent; stale events never become authoritative.
- Unit/contract/integration test source must cover lease loss, revision changes mid-batch, partial Pinecone failure, retries and ack ownership.
- Tests and all validation: **NOT RUN / DEFERRED** until a user-provided execution environment is available.

- Wiring production dispatcher/consumer phải dùng shared repository và lease tenant-scoped.
- Retry/reconcile phải idempotent; event cũ không bao giờ thành nguồn authoritative.
- Test source phải bao phủ lease loss, revision đổi giữa batch, lỗi Pinecone một phần, retry và quyền ack.
- Tests và validation: **CHƯA CHẠY / HOÃN** cho tới khi người dùng cung cấp môi trường thực thi.


## Live source review and handoff — 2026-12-22 / Review source trực tiếp và bàn giao

PR #25's `AclMetadataSyncProcessor` has bounded manifest-scoped updates and post-update ACL revision refresh, but currently serializes only with process-local `asyncio.Lock`. Implementer 2 must replace this with the shared `acquire_acl_sync_lease / validate_acl_sync_lease / release_acl_sync_lease` contract. Validate owner/fencing token and current ACL revision before every batch and after every batch; stop without ack and reconcile if either changes. Keep the authoritative doc-service post-check.

The consumer must call `claim_outbox(event_type="document.acl.sync.requested")` after I1 adds the required event-type filter in PR #32. Do not copy stale F2.1 port/migration files from PR #25. Exact sequence and ownership are in [QA-0011](../qas/QA-0011-outbox-routing-and-task-allocation.md).

Processor `AclMetadataSyncProcessor` của PR #25 đã có batch theo manifest và refresh ACL revision sau update, nhưng hiện chỉ serialize bằng `asyncio.Lock` trong process. Implementer 2 phải thay bằng shared contract `acquire_acl_sync_lease / validate_acl_sync_lease / release_acl_sync_lease`. Validate owner/fencing token và ACL revision hiện tại trước/sau từng batch; dừng, không ack và reconcile nếu có thay đổi. Giữ authoritative post-check của doc-service.

Consumer phải gọi `claim_outbox(event_type="document.acl.sync.requested")` sau khi I1 thêm filter bắt buộc trong PR #32. Không copy port/migration F2.1 cũ từ PR #25. Thứ tự và ownership nằm trong [QA-0011](../qas/QA-0011-outbox-routing-and-task-allocation.md).


## Updated shared-port handoff — PR #33 / Bàn giao shared-port cập nhật — PR #33

PR #33 is the current fresh-master I1 F2.1/F2.3 source candidate. The shared `claim_outbox` signature now requires a non-empty event type. Implementer 2 must call exactly `claim_outbox(event_type="document.acl.sync.requested")`; doc-service owns only `document.ingest.requested`. Do not claim all types and release foreign events.

PR #33 là candidate source F2.1/F2.3 mới từ master của I1. Shared `claim_outbox` hiện bắt buộc event type không rỗng. Implementer 2 phải gọi chính xác `claim_outbox(event_type="document.acl.sync.requested")`; doc-service chỉ sở hữu `document.ingest.requested`. Không claim mọi loại rồi release event của worker khác.

I2 must create a fresh even-task branch and reapply only ACL/Pinecone worker/test files; no port, migration 003, doc-service or task-ledger files. Continue QA-0006 distributed lease/fence checks before/after each batch and do not ack stale events. PR #25 remains a stale source reference, not an integration base.