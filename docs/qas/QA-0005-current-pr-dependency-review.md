# QA-0005 — Current PR dependency and shared repository integration review
# QA-0005 — Rà soát dependency PR và tích hợp repository dùng chung

- **Status / Trạng thái:** CHANGES REQUESTED for cross-task contract alignment; F2.1 foundation is useful but not accepted / YÊU CẦU CHỈNH SỬA để đồng bộ contract liên task; nền tảng F2.1 có tiến triển nhưng chưa nghiệm thu.
- **Review date / Ngày review:** 2026-12-22
- **Master inspected / Master đã kiểm tra:** `e1dd08da108026f3513c56b598aa3e6530523312`
- **Related:** F2.1, F2.2, F2.4, F3.4, F1.3/F7.3; ISSUE-0002, ISSUE-0004, ISSUE-0006, ISSUE-0011, ISSUE-0012; ADR-0001; QA-0001/0004.

## Current repository and PR state / Trạng thái repository và PR

- PR #24 is closed unmerged and explicitly superseded by PR #26. Do not use its branch as a dependency.
- PR #26 is the refreshed F2.1 contract/schema foundation, based on master `e1dd08d`, draft/open, GitHub reports mergeable=true. It adds atomic deletion lifecycle methods and tenant-scoped leased outbox claim/ack/release. It still has no PostgreSQL adapter, executable transactions, production injection or behavioral PostgreSQL integration coverage.
- PR #25 (F2.2) is draft/open but based on the superseded PR #24 branch. It must be refreshed onto the agreed PR #26 contract. Its processor has only process-local `asyncio.Lock`; this is not cross-replica serialization.
- PR #23 (F2.4) is a refreshed draft/open branch from older master `c1e2a249`. Its coordinator defines a second `DeletionRepository` whose method names/signatures do not match PR #26's `DocumentRepository`. It also needs a shared contract for trusted deletion context and atomic CSV dataset cleanup.
- PR #18 (F3.4) remains draft on an older master base and depends on durable document-version creation. PR #20 remains stacked on PR #18 and is not the refreshed PR #23.
- PR #22 (F1.3) remains draft on older master `a0385964`; generic token-provider slice is separate from F7.3 wiring and task 0.3 issuer verification.

## Findings / Phát hiện

### QA-0005-01 — F2.4 coordinator and F2.1 shared port do not align (BLOCKER)

PR #23's coordinator expects `begin_delete`, `load_deletion_context`, `mark_step_complete`, `delete_csv_dataset`, and `complete_delete`. PR #26 exposes `begin_deletion`, `get_document`, `get_chunk_manifest`, `record_deletion_step`, and `complete_deletion`, but no atomic trusted deletion-context read or CSV cleanup operation.

**Required handoff:** Implementer 1 adds the narrow shared repository contract for tenant-scoped deletion context and atomic CSV table/view + registry cleanup + progress recording. Implementer 2 adapts PR #23 coordinator to that exact port and removes its parallel `DeletionRepository` abstraction. Keep Pinecone deletion by persisted manifest IDs, CSV cleanup before object deletion, and S3/object deletion last. Do not put SQL in the coordinator.

PR #23 dùng `begin_delete`, `load_deletion_context`, `mark_step_complete`, `delete_csv_dataset`, `complete_delete`; PR #26 dùng tên/signature khác và thiếu method đọc deletion context cùng cleanup CSV nguyên tử. Implementer 1 bổ sung contract dùng chung tối thiểu; Implementer 2 chuyển coordinator sang đúng port, bỏ abstraction repository thứ hai. Giữ thứ tự vector → CSV → object và không viết SQL trong coordinator.

### QA-0005-02 — Deletion idempotency key must bind to document identity (HIGH)

The migration has `UNIQUE (tenant_id, idempotency_key)`. The adapter contract must explicitly reject reuse of the same tenant-scoped key for a different `doc_id`; it must not return an operation belonging to another document. Replays for the same tenant/doc/key return the existing operation.

Migration có `UNIQUE (tenant_id, idempotency_key)`. Adapter phải reject nếu cùng tenant/key được dùng cho doc_id khác; không được trả operation thuộc document khác. Replay cùng tenant/doc/key mới được reuse operation.

### QA-0005-03 — F2.2 needs cross-replica per-document ordering (BLOCKER)

PR #25's `asyncio.Lock` only serializes one process. Distinct outbox events for the same tenant/document may be processed by separate replicas and overwrite newer Pinecone metadata with an older revision. Add a tenant/document-scoped distributed lease/serialization contract with owner identity and fencing token (or an equivalently reviewed mechanism). The consumer must check ownership/fence before every bounded vector batch, re-read the latest ACL/revision, and only ack the outbox after stable completion. The existing authoritative post-check remains mandatory.

`asyncio.Lock` của PR #25 chỉ khóa trong một process. Các event khác nhau của cùng tenant/document có thể chạy ở nhiều replica và ghi đè metadata revision mới bằng revision cũ. Cần lease/serialization phân tán theo tenant/document, có owner và fencing token (hoặc cơ chế tương đương được review). Consumer kiểm tra lease/fence trước mỗi batch, đọc lại ACL/revision mới nhất và chỉ ack outbox sau khi hoàn tất ổn định. Authoritative post-check luôn bắt buộc.

## Explicit handoffs / Bàn giao cụ thể

- **Implementer 1 — odd:** continue PR #26; add deletion-context/CSV cleanup contract and cross-replica ACL sync lease contract; bind deletion idempotency to tenant+doc; then implement PostgreSQL adapter, transaction semantics, production injection and behavioral coverage. F2.1 remains IN PROGRESS.
- **Implementer 2 — even:** refresh PR #25 from superseded PR #24 to PR #26 after the contract is agreed; implement the distributed ACL sync guard and runtime dispatcher/consumer integration. Refresh PR #23 onto the same shared port; remove duplicate repository interface. Keep PR #18/#20 stacked work separate until F2.1/F3.4 parent integration is ready.
- **F3.4:** preserve document-version FK; only mark indexed after all manifest IDs are persisted. Old-version cleanup remains an explicit acceptance item.
- **F1.3/F7.3:** refresh PR #22 onto latest master; implement downstream server credential wiring separately; operator must answer task 0.3 (Cognito RFC 8707/resource/audience support) or choose the documented Keycloak fallback.
- No tests, migrations, static checks, builds, GitHub Actions or deployments were run. All validation remains NOT RUN / DEFERRED.

- **Implementer 1 — task lẻ:** tiếp tục PR #26; bổ sung contract deletion context/CSV cleanup và lease ACL sync liên replica; ràng buộc idempotency tenant+doc; sau đó làm PostgreSQL adapter, transaction, production injection và behavioral coverage. F2.1 vẫn IN PROGRESS.
- **Implementer 2 — task chẵn:** chuyển PR #25 từ base PR #24 đã superseded sang PR #26 sau khi contract thống nhất; làm distributed ACL guard và dispatcher/consumer runtime. Chuyển PR #23 sang shared port, bỏ repository interface trùng. Giữ PR #18/#20 riêng cho tới khi parent F2.1/F3.4 tích hợp.
- **F3.4:** giữ FK document-version; chỉ INDEXED sau khi persist đủ manifest ID. Old-version cleanup vẫn là acceptance item.
- **F1.3/F7.3:** cập nhật PR #22 theo master mới; triển khai downstream credential wiring riêng; operator phải trả lời task 0.3 về Cognito RFC 8707/resource/audience hoặc chọn Keycloak fallback đã ghi.
- Không chạy tests, migration, static checks, build, GitHub Actions hoặc deployment. Validation vẫn NOT RUN / DEFERRED.


## Branch freshness after review updates — 2026-12-22 / Độ mới của branch sau cập nhật review

Latest master at recheck: `812d81947cf41dfef7f88c781e809d4ce2292387`.

- PR #26 vs master: **6 ahead / 6 behind**, GitHub reports mergeable=false. Implementer 1 must refresh without force-push, preserving the F2.1-owned files and resolving docs/task-ledger overlap.
- PR #23 vs master: **5 ahead / 9 behind**, mergeable=false. Implementer 2 must refresh only F2.4 coordinator/tests after the shared contract changes.
- PR #18 vs master: **16 ahead / 22 behind**. Keep draft; preserve F2.1 document-version FK.
- PR #22 vs master: **16 ahead / 16 behind**, mergeable=false. Refresh only F1.3-owned files; do not overwrite master task ledger.
- PR #25 is **14 ahead / 9 behind PR #26** and still based on superseded PR #24. Reapply only F2.2-owned files on the updated F2.1 contract.
- PR #20 is still the older F2.4 stack on PR #18; PR #23 is the refreshed candidate. No rebase, force-push, merge, test or CI run was performed by Solution Architect.

Master mới nhất tại lần kiểm tra lại: `812d81947cf41dfef7f88c781e809d4ce2292387`. PR #26 đang ahead 6/behind 6 và mergeable=false; PR #23 ahead 5/behind 9 và mergeable=false; PR #18 ahead 16/behind 22; PR #22 ahead 16/behind 16 và mergeable=false; PR #25 ahead 14/behind 9 so với PR #26 và vẫn dựa trên PR #24 đã superseded. PR #20 vẫn là stack F2.4 cũ; PR #23 là candidate đã refresh. Solution Architect không rebase, force-push, merge hoặc chạy test/CI.


## Latest compare refresh — 2026-12-22 / So sánh branch mới nhất

A second compare was run against master `23ccc532a4df49089b58c20998958bc641c6ae7a` (after the ledger update). Current counts at that comparison point:

| PR | Ahead / Behind master | GitHub mergeability |
|---|---:|---|
| #26 | 6 / 8 | false |
| #23 | 5 / 11 | false |
| #18 | 16 / 24 | not relied on |
| #22 | 16 / 18 | false |

PR #25 remains based on the superseded PR #24 branch; its prior comparison against PR #26 was 14 ahead / 9 behind. This QA update itself adds one documentation commit, so implementers must inspect the live master ref immediately before refreshing. No branch updates were performed by the architect.

Đã so sánh lại với master `23ccc532a4df49089b58c20998958bc641c6ae7a` sau cập nhật ledger: PR #26 ahead 6/behind 8, PR #23 ahead 5/behind 11, PR #18 ahead 16/behind 24, PR #22 ahead 16/behind 18. GitHub báo PR #26/#23/#22 mergeable=false. PR #25 vẫn dựa trên PR #24 đã superseded; so sánh trước đó với PR #26 là ahead 14/behind 9. Commit QA này tiếp tục làm master tiến thêm một commit, vì vậy implementer phải kiểm tra ref live ngay trước khi refresh. Architect không cập nhật branch nào.

## Implementer 1 response — 2026-12-22 / Phản hồi Implementer 1 — 2026-12-22

**QA-0005-01 — shared deletion contract added / đã bổ sung**
- Added immutable `DeletionContext` loaded only from tenant-scoped durable rows. It carries document/version identity, exact manifest IDs, object key, source type and optional server-generated CSV identifiers.
- Added `load_deletion_context()` and `delete_csv_dataset_atomic()` to the shared `DocumentRepository` port. The latter requires dropping generated view/table, removing registry row and recording progress in one DB transaction.
- Implementer 2 should consume these exact methods and remove its private `DeletionRepository`; no SQL belongs in the coordinator.

**QA-0005-02 — idempotency binding / ràng buộc idempotency**
- `begin_deletion()` binds a tenant-scoped key to one `doc_id`: same tenant/doc/key reuses the operation; same tenant/key with a different doc raises conflict.
- Migration retains `UNIQUE (tenant_id, idempotency_key)` so cross-document reuse is detected atomically by the adapter.

**QA-0005-03 — distributed ACL ordering / ordering ACL liên replica**
- Added `AclSyncLease` and acquire/renew/validate/release operations with durable monotonic fencing token.
- Added RLS-protected `document_acl_sync_leases` keyed by tenant/document. Consumer must validate owner, fence and expiry and re-read latest ACL revision before every bounded vector batch.
- A process-local `asyncio.Lock` alone is insufficient.

**Branch / PR:** Changes are on feat/rag-mvp-implementer-1-f2-1-shared-contract-v3, created from current master HEAD at run start. Previous PR #26 branch is divergent (6 ahead / 9 behind) and was not force-pushed. PostgreSQL adapter/runtime wiring remain next F2.1 work.

**Validation:** Contract tests authored; tests, migrations, lint, type checks and builds remain NOT RUN / DEFERRED. Later commands: `uv run pytest tests/contracts/test_document_repository_contract.py`; then `uv run pytest`.
