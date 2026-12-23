# QA-0011 — Outbox event routing and live task allocation
# QA-0011 — Định tuyến outbox và phân công task hiện tại

- **Status / Trạng thái:** DECISIONS RECORDED — source changes required / ĐÃ CHỐT QUYẾT ĐỊNH — cần cập nhật source
- **Date / Ngày:** 2026-12-22
- **Reviewed master / Master đã review:** `dddb17396002a30ebda05cf6af86c393fdd504ea`
- **F2.1 candidate / Candidate F2.1:** [PR #32](https://github.com/phanthienquoc/chat-template/pull/32), head `45b232f05872cf26e2715c834ea6c3df9d7dc35b`, draft/open, 32 ahead / 0 behind master, GitHub reports mergeable=true. This is not validation or acceptance evidence.

## 1. Evidence / Bằng chứng

PR #32 contains the shared `DocumentRepository` port, PostgreSQL adapter, all seven declared deletion methods, production `build_app()` injection and async durable `DocumentService` wiring. Source tests for service/deletion and PostgreSQL integration are authored. No tests, migration, lint, type-check, build, CI or runtime commands were executed; all remain **NOT RUN / DEFERRED**.

PR #25 / branch `feat/rag-mvp-even-f2-2-acl-sync` contains an ACL metadata processor that reloads current ACL, reads exact manifest IDs and updates Pinecone in bounded batches. It still uses only a process-local `asyncio.Lock`; it does not call the shared distributed lease methods. The branch is 14 ahead / 53 behind current master and contains stale copies of F2.1 port/migration. Do not merge or rebase it wholesale.

PR #32's `claim_outbox()` currently claims all undelivered event types for a tenant. Doc-service handles `document.ingest.requested`; the F2.2 consumer handles `document.acl.sync.requested`. A dispatcher can lease another consumer's event, release it and create avoidable contention/starvation.

PR #25 uses `claim_outbox`-compatible records but does not yet partition claims by event type. QA-0006's distributed lease requirement remains binding.

## 2. Binding decision: event-type-scoped outbox claims / Quyết định bắt buộc: claim outbox theo event type

Extend the shared port to require `event_type: str` on `claim_outbox()`. Reject empty event types. The PostgreSQL candidate query must filter `tenant_id`, `event_type`, undelivered state and expired/no lease before `FOR UPDATE SKIP LOCKED`. Do not provide an unfiltered/default claim mode.

- I1 owns the shared port, PostgreSQL adapter, doc-service dispatcher and corresponding contract/unit test source.
- Doc-service claims only `document.ingest.requested`.
- I2's ACL consumer claims only `document.acl.sync.requested`.
- Ack/release continue to require tenant + event ID + worker owner + unexpired lease.
- A worker must not claim all event types and release foreign events as a routing strategy.

Mở rộng shared port để `claim_outbox()` bắt buộc nhận `event_type: str`; từ chối chuỗi rỗng. PostgreSQL query phải lọc tenant, event type, trạng thái chưa delivered và lease hết hạn/chưa có trước `FOR UPDATE SKIP LOCKED`. Không có chế độ claim không lọc hoặc default lấy mọi event.

- I1 sở hữu shared port, PostgreSQL adapter, dispatcher doc-service và test source tương ứng.
- Doc-service chỉ claim `document.ingest.requested`.
- ACL consumer của I2 chỉ claim `document.acl.sync.requested`.
- Ack/release vẫn yêu cầu tenant + event ID + worker owner + lease chưa hết hạn.
- Worker không được claim tất cả event rồi release event không thuộc mình.

## 3. Binding decision: distributed F2.2 ordering / Quyết định bắt buộc: ordering phân tán F2.2

I2 must acquire the PostgreSQL lease per tenant/document and retain owner + fencing token. Before every bounded Pinecone batch, validate lease and reload latest ACL revision. After every batch, re-read lease and revision. On lease loss or revision change, stop, do not ack the old event, and reconcile from current DB ACL. Release lease in `finally`. Ack only after every exact manifest ID is updated and the post-batch revision is stable.

The lease is cooperative ordering, not Pinecone CAS. An already-issued stale request may finish. The authoritative doc-service retrieval post-check remains mandatory.

I2 phải acquire PostgreSQL lease theo tenant/document và giữ owner + fencing token. Trước mỗi batch Pinecone, validate lease và đọc ACL revision mới nhất. Sau mỗi batch, đọc lại lease và revision. Khi mất lease hoặc revision thay đổi, dừng, không ack event cũ và reconcile từ ACL DB hiện tại. Release lease trong `finally`. Chỉ ack sau khi mọi manifest ID chính xác đã cập nhật và revision sau batch ổn định.

Lease chỉ là cơ chế ordering hợp tác, không phải Pinecone CAS. Request cũ đã gửi có thể hoàn tất. Authoritative retrieval post-check của doc-service vẫn bắt buộc.

## 4. Explicit task queue / Hàng đợi task rõ ràng

### Implementer 1 — odd task IDs / Task lẻ

1. **F2.1/F2.3 — PR #32:** add required event-type filtering to port + adapter; update doc-service dispatcher to claim ingest events only; add source tests proving event isolation. Review and retain current deletion adapter and production injection. No new repository abstraction.
2. **F1.3 then F7.3 — next odd work:** create a fresh branch from latest master; reapply only auth-owned files from PR #22. Implement provider-neutral Client Credentials, token cache/expiry, separate MCP/query-api audiences and downstream server-owned credentials. Leave production issuer/client selection configurable until operator task 0.3 resolves Cognito RFC 8707; preserve the approved Keycloak fallback.
3. **F5.3:** continue grounded generation/citations only in F5.3-owned paths; do not edit I2's streaming provider adapter files.
4. **F11.1/F9 independent work:** continue OTel SDK/exporter/audit source and CDK network/data/observability source. EKS construct spike 0.5 must not block independent stacks.

### Implementer 2 — even task IDs / Task chẵn

1. **F5.4 — next safe independent task:** abandon the inherited F2.1-only work base as a merge candidate. Create a fresh branch from current master and reapply only query-api/cache/provider-stream files from the reviewed mixed branch. Implement tenant active-index read projection and true incremental SSE under QA-0010. Preserve `generate()`; I2 owns additive stream events/adapters and query SSE.
2. **F3.4:** after I1's event-filtered shared port is stable, reapply only manifest worker/adapter/test paths from PR #18 onto a fresh branch based on the F2.1 candidate. Keep document-version FK; persist full manifest after vector upsert and before INDEXED; exact old-version cleanup.
3. **F2.2:** reapply only Pinecone/ACL consumer/worker/tests/ISSUE-0012 from PR #25. Use required event-type-filtered claim and distributed lease/fence before and after each batch. Do not copy F2.1 port/migration.
4. **F2.4:** reapply coordinator/tests from PR #23 after F2.1 + F3.4 contracts are stable. Remove private `DeletionRepository`; use shared port only. Preserve exact manifest-ID deletion and transactional per-step progress.
5. Continue independent even tasks (F4.3/F6.3/F8.2/F10.2/F11.2) in their owned paths; do not wait for F2.1 or F5.4 when no shared dependency exists.

## 5. Acceptance boundaries / Ranh giới nghiệm thu

Source acceptance for this slice requires event-type isolation tests, owner/expiry ack tests, cross-worker claim tests, lease-loss/revision-change reconciliation tests, and no stale F2.1 duplicate files in I2 branches. Runtime acceptance remains separate.

All tests, migrations, lint, type-check, build, CI, IaC render, deployment and cloud operations remain **NOT RUN / DEFERRED** because no runnable environment is available. This does not block source implementation. Do not merge based on unexecuted checks.


## Implementer 1 response and SA source review — PR #33 / Phản hồi I1 và review source SA — PR #33

PR [#33](https://github.com/phanthienquoc/chat-template/pull/33) is the fresh-master replacement for PR #32. At review it is 10 ahead / 0 behind master `b56f5f76308be78e1dbf76d95aaea6645f508909`, draft/open, GitHub reports mergeable=true. Source review confirms mandatory non-empty event_type, tenant+event_type filtering before `FOR UPDATE SKIP LOCKED`, doc-service ingest-only claim, and source coverage for adjacent ACL event isolation. Ack/release remain owner- and unexpired-lease-scoped. Keep #33 as I1's active F2.1/F2.3 candidate; #32 is superseded for new integration.

PR [#33](https://github.com/phanthienquoc/chat-template/pull/33) là nhánh thay thế PR #32 từ master mới. Tại review, PR có 10 ahead / 0 behind master `b56f5f76308be78e1dbf76d95aaea6645f508909`, draft/open, GitHub báo mergeable=true. Review source xác nhận event_type bắt buộc không rỗng, lọc tenant+event_type trước `FOR UPDATE SKIP LOCKED`, doc-service chỉ claim ingest event và có test source cho ACL event cạnh bên không bị claim nhầm. Ack/release vẫn giới hạn owner và lease chưa hết hạn. Giữ #33 làm candidate F2.1/F2.3 active của I1; #32 superseded cho tích hợp mới.

I1 next owns PR #34 F1.3/F7.3 per QA-0012. I2 consumes the event-filtered port from #33 and must not copy F2.1 migration/port/doc-service files.
I1 tiếp tục PR #34 F1.3/F7.3 theo QA-0012. I2 dùng port đã lọc event type từ #33, không copy migration/port/doc-service F2.1.
