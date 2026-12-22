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

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §§2–4.

- **Implementer 2 owns F2.2** and must persist the ACL update plus tenant acl_version increment in one PostgreSQL transaction, then write an ACL-metadata-sync outbox event in that same transaction.
- The worker consumes the event idempotently, reads the authoritative ACL snapshot and exact chunk IDs from the durable manifest, then updates metadata for those IDs only.
- Keep the authoritative doc-service access post-check mandatory. Revocation is fail-closed immediately; grants may remain unavailable until metadata sync completes. Do not weaken pre/post-filter rules to hide this delay.
- F2.2's durable write depends on the F2.1 repository foundation (Implementer 1); Implementer 2 can define the handler/worker against the agreed port but must not duplicate persistence.
- No blocker to independent even tasks; this issue remains open until the outbox and vector metadata update path exist.


## PR #25 implementation and distributed ordering blocker — 2026-12-22 / Implementation PR #25 và blocker thứ tự liên replica — 2026-12-22

- Implementer 2 has a partial processor on draft PR #25 / branch `feat/rag-mvp-even-f2-2-acl-sync`. It reloads authoritative document ACL, reads exact manifest IDs, updates Pinecone in bounded batches (<=100) and concurrency (<=4), and rechecks revision.
- PR #25 is stacked on the superseded PR #24 branch, not the refreshed PR #26 contract. Rebase/apply only F2.2-owned paths onto PR #26 after its contract is agreed; never merge the stale parent branch.
- The current `asyncio.Lock` serializes only within one process. It does not prevent two replicas processing distinct events for the same tenant/document. Before multi-replica rollout, add a tenant/document-scoped distributed lease/serialization guard with owner + fencing token (or an equivalent reviewed mechanism); validate ownership/fence before each vector batch and ack only after stable latest-revision completion. See QA-0005.
- F2.2 remains IN PROGRESS / not accepted: durable ACL mutation + tenant epoch + outbox transaction, production dispatcher/consumer wiring, F3.4 manifest integration and cross-replica ordering are outstanding. Authoritative ACL post-check remains mandatory; revocations fail closed while grants may lag.
- Tests remain NOT RUN / DEFERRED.

## PR #27 lease/fencing contract — 2026-12-22 / Contract lease-fencing PR #27

The current F2.1 candidate PR #27 adds `acquire_acl_sync_lease`, `renew_acl_sync_lease`, `validate_acl_sync_lease` and `release_acl_sync_lease` with tenant/document identity, owner and monotonic fencing token. Implementer 2 must refresh F2.2 onto this exact shared port; the old PR #25 parent (PR #24) is superseded.

**Important consistency limit:** the lease is a cooperative distributed ordering guard, not a transactional fence at Pinecone. Pinecone metadata updates do not accept the repository fencing token as a conditional-write precondition; an already-issued stale batch may finish after lease loss. Before each batch, validate owner/token/expiry and load the current ACL revision. After each batch, re-read revision and lease; if either changed, do not acknowledge the old outbox event and enqueue/retry a latest-authoritative-state reconciliation. This ensures eventual convergence. The authoritative doc-service post-check remains mandatory and prevents stale/revoked ACL metadata from authorizing retrieval. Never claim the Pinecone write itself is atomically fenced.

PR #27 bổ sung lease theo tenant/document, owner và fencing token tăng đơn điệu. Đây là guard điều phối worker hợp tác, không phải fence nguyên tử ở Pinecone. Request cũ đã gửi có thể hoàn tất sau khi lease mất. Trước batch phải validate lease và revision; sau batch đọc lại revision/lease. Nếu đổi, không ack event cũ và phải reconcile từ ACL mới nhất. Authoritative post-check tiếp tục là lớp bảo mật bắt buộc.


## PR #29 dependency refresh — 2026-12-22 / Cập nhật dependency PR #29 — 2026-12-22

PR #29 now carries the shared F2.1 port and a partial PostgreSQL adapter, but it does not yet implement `update_acl`, outbox claim/ack/release or distributed lease methods. PR #25 remains 14 ahead / 19 behind master and diverged; its diff includes shared F2.1 port, migration and contract-test paths. Implementer 2 must reapply only F2.2-owned Pinecone adapter/consumer/worker/tests/ISSUE-0012 files onto the latest shared port from PR #29. Do not merge stale shared-port or migration copies. Follow QA-0006 for lease ownership, per-batch validation, post-batch revision check, reconciliation and mandatory authoritative post-check.

PR #29 đã có shared port và adapter PostgreSQL một phần nhưng chưa implement `update_acl`, outbox claim/ack/release hoặc distributed lease. PR #25 đang diverged 14 ahead / 19 behind và chứa cả file shared F2.1. Implementer 2 chỉ reapply file F2.2 sở hữu lên shared port mới; không mang bản sao port/migration cũ. Áp dụng QA-0006 và giữ authoritative post-check.


## Current F2.2 handoff — PR #30 shared repository / Bàn giao F2.2 hiện tại — shared repository PR #30

PR #30 now implements the shared F2.1 ACL mutation/outbox and distributed lease methods on its branch. PR #25 is still stacked on the superseded port-only branch `feat/rag-mvp-implementer-1-f2-1-repository-port`, and its comparison to current master is 14 ahead / 27 behind. It must not be merged as-is.

Implementer 2 must create a fresh branch from PR #30 HEAD and reapply only F2.2-owned files (Pinecone metadata updater, ACL worker, F2.2 tests and ISSUE-0012). Do not copy PR #25's stale repository port, migration 003, F2.1 tests or ledger. Use PR #30's `update_acl`, `claim_outbox`, ack/release and ACL lease/fencing methods.

Implementer 2 tạo branch mới từ head PR #30 và chỉ apply file F2.2 sở hữu (Pinecone metadata updater, ACL worker, test F2.2 và ISSUE-0012). Không copy repository port, migration 003, test F2.1 hoặc ledger cũ trong PR #25. Dùng các method `update_acl`, `claim_outbox`, ack/release và ACL lease/fencing của PR #30.

Follow QA-0006 exactly: validate lease owner/token/expiry and reload latest ACL revision before every batch; after every batch re-read both; if lease/revision changes, stop and do not ack the stale event; reconcile from current DB ACL. The lease is not Pinecone CAS. Keep authoritative retrieval ACL post-check mandatory.

Áp dụng đúng QA-0006: validate lease và đọc ACL revision mới nhất trước mỗi batch; sau mỗi batch đọc lại cả hai; nếu lease/revision đổi thì dừng, không ack event cũ và reconcile từ ACL DB mới nhất. Lease không phải Pinecone CAS. Luôn giữ authoritative ACL post-check ở retrieval.

No environment is currently available. Implement the worker/dispatcher interfaces, production code and test source only; all tests/CI/static/build/runtime validation remain **NOT RUN / DEFERRED**.


## SA live branch reconciliation — 2026-12-22 / Đối chiếu nhánh trực tiếp của SA

PR #25 is still based on the superseded F2.1 port branch and compares 14 ahead / 39 behind current master `2e8ea05da31ddd689642454be1c4a23893aa5952`. It must not be merged or rebased wholesale. Implementer 2 should later reapply only the Pinecone metadata updater, ACL worker, F2.2 tests and ISSUE-0012 onto the stable shared-port integration base.

F2.2 remains sequenced after durable F3.4 manifest and F2.1 outbox/lease integration. Preserve QA-0006: per-document distributed lease is a cooperative ordering guard, not Pinecone CAS; validate lease/revision before and after each batch, do not ack stale events, reconcile from latest authoritative ACL, and retain mandatory retrieval ACL post-check. No runtime environment is required to author worker/adapter/test source; validation is **NOT RUN / DEFERRED**.


## Current F2.2 source gap — PR #25 / Khoảng trống source F2.2 hiện tại — PR #25

PR #25's current processor still uses process-local `asyncio.Lock`; it does not acquire/validate/release the shared PostgreSQL per-document lease. This is not safe across replicas and does not satisfy QA-0006. I2 must reapply only F2.2-owned files onto a fresh branch and implement lease/fencing checks before and after each bounded vector batch. On lease loss or revision change, stop and do not acknowledge the stale event; reconcile from latest DB ACL. Lease is not Pinecone CAS and authoritative retrieval post-check remains mandatory.

The shared outbox claim must be event-type scoped (QA-0011): F2.2 claims only `document.acl.sync.requested`. I1 owns the required port/adapter filter; I2 owns the consumer call and ACL worker. PR #25's stale F2.1 port/migration files must not be copied.

Processor hiện tại của PR #25 vẫn chỉ dùng `asyncio.Lock` trong process; chưa acquire/validate/release PostgreSQL lease theo document. Cách này không an toàn liên replica và chưa đáp ứng QA-0006. I2 phải chỉ reapply file F2.2 lên branch mới, implement lease/fencing trước và sau từng vector batch. Khi mất lease hoặc revision đổi, dừng và không ack event cũ; reconcile từ ACL DB mới nhất. Lease không phải Pinecone CAS và authoritative retrieval post-check vẫn bắt buộc.

Outbox claim phải lọc event type (QA-0011): F2.2 chỉ claim `document.acl.sync.requested`. I1 sở hữu filter port/adapter; I2 sở hữu call của consumer và ACL worker. Không copy port/migration F2.1 cũ từ PR #25.
