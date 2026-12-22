# ISSUE-0002 — Document metadata persistence is still in-memory

- **Status:** Open
- **Severity:** High
- **Affected area:** F2 document service, ACL and ingestion lifecycle

## Observation

The current `DocumentService` keeps document records, ACL assignments, principal groups, job IDs and status in process memory. A process restart loses these records. The initial PostgreSQL schema exists, but a repository adapter and transactional persistence layer have not yet replaced the in-memory store.

## Required work

1. Implement Postgres repositories for documents, versions, ACL, chunk manifests and ingest jobs.
2. Persist upload registration and job publication using an outbox or another reliable transaction boundary.
3. Persist ACL changes and increment `acl_version` transactionally.
4. Implement document status and ingest-context reads from Postgres.
5. Add repository integration tests using a disposable local Postgres service and tenant-RLS assertions.

## Current safeguards

- User-provided tenant IDs are not accepted as public request context; service methods use verified `TenantContext`.
- Internal ACL and ingest-context endpoints require a service bearer token.
- Object upload completion checks declared size and SHA-256 before publishing the ingestion event.
- Pinecone retrieval applies tenant and ACL pre-filtering and an authoritative doc-service post-check.

## Impact

Do not use the in-memory document repository as a durable staging or production backend. Continue independent features while implementing the Postgres repository.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §§2–3.

- **Owner / Người phụ trách:** Implementer 1 owns F2.1/F2.3 (odd IDs); Implementer 2 owns F2.2/F2.4 (even IDs). Implementer 2 must consume the shared repository port and must not build a second persistence layer.
- Implement a repository port and PostgreSQL adapter for documents, versions, ACL, ingest jobs, chunk manifests, tenant ACL/index state, deletion operations and outbox records. Keep the in-memory implementation only as a test adapter.
- All tenant transactions must set transaction-local app.tenant_id; write paths must not use rag_readonly.
- Upload registration persists document/version/owner ACL atomically. Completion verifies S3 HEAD/checksum, then commits an idempotent job + outbox record; a dispatcher publishes to SQS after commit. Do not claim cross-system atomicity.
- This is still open: no durable repository implementation is present in current master. F2.4 and F2.2 depend on this shared foundation; unrelated work must continue.
- Validation remains NOT RUN / DEFERRED.


## Solution Architect dependency contract — 2026-12-22 / Hợp đồng dependency của Solution Architect — 2026-12-22

**Verified master state / Trạng thái master đã xác minh:** F2.1 is not implemented on master. The SQL tables in migration `001_initial_schema.sql` do not replace a repository adapter. `DocumentService` still owns in-memory dictionaries, and the production `build_app()` constructs it without a repository dependency.

F2.1 chưa được implement trên master. Các bảng SQL trong migration `001_initial_schema.sql` không thay thế repository adapter. `DocumentService` vẫn sở hữu dictionary trong memory và `build_app()` production chưa inject repository.

**Implementer 1 — required deliverables / Đầu ra bắt buộc:**
1. Add one shared async `DocumentRepository` port under `packages/rag-contracts`; keep domain/service code independent of psycopg and SQL.
2. Add PostgreSQL adapter under doc-service infrastructure and inject it from `services/doc-service/rag_doc_service/main.py`. In-memory adapter may remain only for tests.
3. Port must cover document + version + initial owner ACL atomic creation; tenant-scoped document/version/ACL reads; compare-and-set status transitions; idempotent ingest-job and outbox insert/read/mark-delivered; tenant `acl_version` and `active_index`; manifest read/write; deletion-operation progress.
4. Every transaction sets transaction-local `app.tenant_id`; write paths use a write-capable role, never `rag_readonly`. S3 HEAD/checksum is outside the DB transaction; job + outbox are committed together; SQS publish happens after commit and is not described as atomic with PostgreSQL.
5. Add an additive migration for `document_acl.acl_revision` (per-document monotonic revision) and any missing uniqueness/index constraints. Keep `tenants.acl_version` tenant-wide. Apply QA-0001 semantics; do not overload the two revisions.

**Implementer 2 — consume, do not duplicate / Implementer 2 dùng chung, không tạo bản sao:**
- F2.2 must use the shared port for ACL mutation + outbox; F2.4 must use the shared port for deletion state and progress. Do not add a second repository/connection/session abstraction in either even-task branch.
- F3.4 must create the document-version row through the same durable identity before inserting the manifest. Keep the foreign key; do not bypass it.

**Current PR state / Trạng thái PR:** PR #18 (F3.4) and PR #20 (F2.4) remain draft/stacked and are not merged. The durable F2.1 foundation is the critical path. Implementer 1 must publish the shared port + adapter first; Implementer 2 should keep coordinator/manifest work isolated against that contract and rebase/apply onto latest master without force-push.

Validation remains **NOT RUN / DEFERRED**. No unit tests, CI, static checks or builds were run.


## PR #26 refreshed contract status — 2026-12-22 / Trạng thái contract được refresh tại PR #26 — 2026-12-22

- PR #24 was closed unmerged and superseded. Current F2.1 contract work is PR #26, branch `feat/rag-mvp-implementer-1-f2-1-repository-v2`, based on master `e1dd08d`.
- PR #26 addresses QA-0004 by adding atomic deletion lifecycle methods and tenant-scoped outbox polling with transaction-local RLS context, SKIP LOCKED, bounded lease, worker-scoped ack/release.
- New integration gaps are recorded in [QA-0005](../qas/QA-0005-current-pr-dependency-review.md): shared deletion-context + atomic CSV cleanup contract; tenant+doc binding for idempotency-key reuse; distributed ACL-sync lease/fencing contract.
- F2.1 is still contract/schema-only and IN PROGRESS: no PostgreSQL adapter, transactional method bodies, production injection, durable DocumentService replacement or behavioral PostgreSQL coverage. Keep task 2.1/2.3 unchecked.
- Implementer 1: address QA-0005 contract items before freezing the shared port, then implement adapter/wiring. Implementer 2: consume only the shared port; do not retain a parallel DeletionRepository. Tests and migration remain NOT RUN / DEFERRED.

## PR #27 shared-contract progress — 2026-12-22 / Tiến độ shared contract PR #27

PR #27 (`feat/rag-mvp-implementer-1-f2-1-shared-contract-v3`) is the current F2.1 candidate, based on master `17a943aa2815e8f7ef087b0b8dc23dac74f418d6` and 6 commits ahead / 0 behind at review. It adds the shared deletion context, atomic CSV cleanup/progress contract, tenant+document idempotency rule, ACL-sync lease/fencing port, additive RLS migration and contract-test source. PR #26 is superseded for current implementation; do not stack new work on it.

This is contract/schema progress only. F2.1 remains IN PROGRESS until Implementer 1 supplies the PostgreSQL adapter with real transaction semantics, production `build_app()` injection, durable replacement for in-memory document/version/ACL/job state, and behavioral PostgreSQL coverage. Every DB operation must set transaction-local `app.tenant_id`; SQS publish occurs after DB commit and is not described as atomic with PostgreSQL. In-memory persistence may remain only as a test adapter.

Implementer 2 must now target PR #27's exact `DocumentRepository` port; do not define a parallel repository. Keep F2.2 and F2.4 implementation isolated in their own paths. Validation remains NOT RUN / DEFERRED.

PR #27 là candidate F2.1 hiện tại, đã có tiến triển contract/schema nhưng chưa có adapter PostgreSQL, transaction thực thi, production injection hoặc behavioral PostgreSQL coverage. F2.1 chưa hoàn thành. Implementer 2 phải dùng đúng shared port của PR #27; không tạo repository song song.


## PR #29 PostgreSQL adapter progress — 2026-12-22 / Tiến độ PostgreSQL adapter PR #29 — 2026-12-22

PR #29 (`feat/rag-mvp-implementer-1-f2-1-postgres-adapter`, HEAD `60b76790a6465253ec9a088ff15d6c6d6becc4c4`) is based on inspected master `bf873025c3e48fc4c6eb522914df6d2d689a3eb5`, 14 commits ahead / 0 behind, draft/open. It adds the first executable PostgreSQL adapter slice: atomic document/version/owner-ACL creation; tenant-scoped document/status/ingest-context reads; status CAS; tenant active-index get/set; full-key chunk-manifest read/write; transaction-local `app.tenant_id`; constrained `rag` DML grants; and PostgreSQL integration-test source.

Đây là tiến độ implementation thực chất, vì vậy các nhận định cũ “chưa có adapter” chỉ còn đúng đối với **master**, chưa đúng với branch PR #29. Tuy nhiên PR chưa merge và production `DocumentService/build_app()` vẫn chưa được inject adapter.

**Remaining / Còn thiếu:** `complete_upload` + job/outbox transaction; ACL mutation + `acl_revision` + tenant `acl_version` + outbox; `set_principal_groups/resolve_acl/can_access`; outbox claim/ack/release; distributed ACL lease; deletion lifecycle/context/CSV cleanup; production injection; behavioral PostgreSQL coverage. Migration có bảng `tenant_principal_groups` nhưng chưa đủ nếu port methods chưa có implementation.

**Handoff:** Implementer 1 tiếp tục PR #29 theo [QA-0007](../qas/QA-0007-pr29-postgres-adapter-review.md). Implementer 2 chỉ consume shared port; không tạo repository khác. F2.1/F2.3 vẫn IN PROGRESS. Validation NOT RUN / DEFERRED; migration không được chạy trong lượt review này.


## Current PR #30 reconciliation — 2026-12-22 / Đối chiếu PR #30 hiện tại

PR #30 (`feat/rag-mvp-implementer-1-f2-1-outbox-acl`, HEAD `82ee291435566d50e9242fcddcc59d246ce462e9`) is the current F2.1 implementation candidate, 15 commits ahead / 0 behind inspected master `48c69d4686b3deca70a54870982b8bb9a1634ee3`, draft/open. PR #29 is closed/superseded; do not merge it independently.

**Implemented on PR #30:** shared DocumentRepository port; PostgreSQL document/version/owner-ACL persistence; status CAS; active-index and manifest read/write; transactional complete_upload + ingest job + outbox; ACL mutation + document acl_revision + tenant acl_version + ACL outbox; principal-group resolution/access; tenant-scoped outbox claim/ack/release; distributed ACL sync lease/fencing. Integration test source is authored but NOT RUN / DEFERRED.

**Remaining F2.1:** the shared port already declares seven deletion methods, but the PostgreSQL adapter does not yet implement them: get_deletion_progress, begin_deletion, load_deletion_context, delete_csv_dataset_atomic, record_deletion_step, fail_deletion, complete_deletion. Production main.py does not inject PostgresDocumentRepository; DocumentService still owns in-memory dictionaries. Complete these in PR #30; do not create a second repository or alter the shared port without a demonstrated gap.

**Implementer 1 handoff:** finish deletion adapter semantics and production DocumentService/build_app wiring; add behavioral test source for authorization, idempotency conflict, transaction rollback, RLS, deletion retries and adapter injection. Preserve S3 HEAD/checksum verification outside the DB transaction; persist job+outbox atomically; publish SQS only after commit. Keep F2.1/F2.3 unchecked until implementation is complete; runtime acceptance remains pending.

**Current phase / Giai đoạn hiện tại:** no runnable environment is available. Continue interface/schema/SQL-source/production-code/test-source work. Do NOT run tests, lint, type-check, build, Docker Compose, migrations, CI, Helm/CDK validation, deployment or cloud operations. All validation remains **NOT RUN / DEFERRED**.


## SA live allocation — 2026-12-22 / Phân công trực tiếp của SA

Latest master is `2e8ea05da31ddd689642454be1c4a23893aa5952`. PR #30 head `82ee291435566d50e9242fcddcc59d246ce462e9` remains the sole F2.1 implementation candidate and is 15 ahead / 12 behind current master. Keep it draft; do not merge while diverged.

Implementer 1 must finish the seven deletion methods already declared by the shared port and wire `PostgresDocumentRepository` into production `build_app()/DocumentService`. No new repository abstraction or contract redesign is needed unless a concrete missing use case is evidenced. Keep in-memory state only as an explicit test fake. Add source tests for rollback, idempotency collision, authorization, RLS, deletion retry and dependency injection; do not execute them.

Implementer 2 must not edit these doc-service repository/adapter paths. It may consume the PR #30 port from its isolated even-task branch. All runtime validation remains **NOT RUN / DEFERRED**.


## PR #32 source review and outbox routing decision — 2026-12-22 / Review source PR #32 và quyết định định tuyến outbox

PR [#32](https://github.com/phanthienquoc/chat-template/pull/32) is the current fresh-master F2.1/F2.3 implementation candidate. It contains the PostgreSQL adapter, seven deletion methods, durable service methods and production `build_app()` injection. Keep the PR draft/unmerged; tests, migration, app startup and runtime behavior are **NOT RUN / DEFERRED**.

One shared-port correction is required before source handoff: `claim_outbox()` must require `event_type: str` and filter it in the SQL candidate query. Doc-service claims only `document.ingest.requested`; the ACL consumer claims only `document.acl.sync.requested`. This prevents dispatchers from leasing and releasing each other's events. I1 owns the port/adapter/doc-service change and source tests. See [QA-0011](../qas/QA-0011-outbox-routing-and-task-allocation.md).

PR [#32](https://github.com/phanthienquoc/chat-template/pull/32) là candidate triển khai F2.1/F2.3 mới từ master. PR đã có PostgreSQL adapter, bảy deletion method, service bền vững và production `build_app()` injection. Giữ PR draft/chưa merge; test, migration, app startup và runtime behavior vẫn **NOT RUN / DEFERRED**.

Cần sửa shared port trước handoff: `claim_outbox()` bắt buộc nhận `event_type: str` và lọc trong SQL candidate query. Doc-service chỉ claim `document.ingest.requested`; ACL consumer chỉ claim `document.acl.sync.requested`. Việc này ngăn dispatcher claim rồi release event của worker khác. I1 sở hữu port/adapter/doc-service và test source. Xem [QA-0011](../qas/QA-0011-outbox-routing-and-task-allocation.md).


## Current source candidate — PR #33 / Candidate source hiện tại — PR #33

PR #33 is now the fresh-master I1 F2.1/F2.3 candidate replacing PR #32 for new integration. It includes the shared port, PostgreSQL adapter, deletion lifecycle/CSV cleanup, production durable DocumentService wiring and event-type-scoped outbox claim. Source review confirms `claim_outbox(event_type)` is required and filters tenant + event type before SKIP LOCKED; doc-service claims only ingest events. PR #33 remains draft; source tests and all runtime validation are NOT RUN / DEFERRED.

PR #33 hiện là candidate F2.1/F2.3 mới từ master, thay PR #32 cho tích hợp mới. PR có shared port, PostgreSQL adapter, deletion lifecycle/CSV cleanup, production DocumentService bền vững và outbox claim theo event type. Review source xác nhận `claim_outbox(event_type)` bắt buộc và lọc tenant + event type trước SKIP LOCKED; doc-service chỉ claim ingest event. PR #33 vẫn draft; test source và mọi runtime validation NOT RUN / DEFERRED.

I1 owns PR #33 and must preserve its odd-task file boundary. I2 consumes the shared port but must not copy its migration, adapter, doc-service or ledger files. Next I1 work: PR #34 F1.3/F7.3 using QA-0012.

## SA escalation resolution — QA-0014 / Giải quyết escalation SA — QA-0014

SA selected option A and issued the exact file-by-file reapplication map in [QA-0015](../qas/QA-0015-f2-1-reconciliation-decision.md). The four overlapping doc-service files were fetched from current master and PR #33 and compared directly:

- `pyproject.toml`: PR adds the required direct psycopg dependency.
- `app.py`: PR adds async durable service calls, ACL revision response and principal-groups route; current master has no unique route/behavior that must be retained.
- `main.py`: PR adds required DATABASE_URL and production PostgresDocumentRepository injection while retaining existing OAuth/S3/SQS setup.
- `service.py`: PR replaces process-local dictionaries/direct publish with the durable repository and outbox flow; current master is the old in-memory implementation.

**I1 next action:** create a new branch from the latest master SHA, reapply the exact nine source/test paths listed in QA-0015, omit stale docs/ledger snapshots, and stop if a new master-only hunk appears. Do not retry blind file copying to the old branch. PR #33 remains a source reference and must not be merged wholesale.

**Acceptance remains pending:** source review only; all tests, migration execution and runtime checks remain NOT RUN / DEFERRED.


## Fresh-master candidate update — PR #39 / Cập nhật candidate fresh-master — PR #39

PR #39 is the current I1 F2.1/F2.3 integration candidate, based on inspected master 8e300fcc64d2354d85df608967000d36aec80d86 and 9 commits ahead / 0 behind at comparison time. Its changed paths match the nine-path QA-0015 reapplication map exactly: shared port, migration 003 source, PostgreSQL adapter, doc-service dependency/app/main/service and unit/PostgreSQL integration test source.

PR #39 hiện là candidate tích hợp F2.1/F2.3 của I1, dựa trên master đã kiểm tra 8e300fcc64d2354d85df608967000d36aec80d86 và 9 commit ahead / 0 behind tại thời điểm compare. Changed paths khớp chính xác file map chín path QA-0015.

I1 handoff: review complete DocumentRepository method coverage and transaction/RLS behavior; preserve event-type-filtered outbox, owner/lease-scoped ack/release, atomic deletion/CSV cleanup and production repository injection. Add source tests for rollback, RLS, idempotency collision, event isolation and deletion retry. Keep draft; F2.1/F2.3 remain IN PROGRESS until later runtime acceptance. PR #33 is a source reference only.

Bàn giao I1: review đầy đủ method coverage và transaction/RLS; giữ outbox filter event type, ack/release có owner/lease, deletion/CSV atomic và production injection. Bổ sung test source cho rollback, RLS, idempotency, event isolation và deletion retry. Giữ draft; PR #33 chỉ là source reference.


## Fresh-master QA-0016 candidate — PR #42 / Candidate fresh-master QA-0016 — PR #42

PR #42 replaces PR #39 as the active I1 F2.1/F2.3 review candidate. It is based on latest inspected master \`d71aa0f854b0ba046a4e26db745131145c1e4406\`, contains the exact nine QA-0015 source/test paths plus a production build_app injection test, and adds source tests for:
- transaction rollback after the document row has been inserted but version insertion fails;
- FORCE RLS read/update isolation when \`app.tenant_id\` is unset;
- production \`build_app()\` PostgreSQL repository injection and DATABASE_URL fail-fast;
- existing idempotency collision, event-type isolation and deletion retry coverage remains in the integration source.

All tests/migrations/static/build/runtime validation remain NOT RUN / DEFERRED. F2.1/F2.3 remain IN PROGRESS; PR #42 must remain draft/unmerged until review and runtime acceptance. PR #39 is superseded; PR #33 remains a source reference only.


## QA-0016 source hardening — deletion finalization consistency / Gia cố source QA-0016 — tính nhất quán khi hoàn tất deletion

PR #42 source review found that `complete_deletion()` updated the operation row to DELETED, then updated the document row with a status predicate but did not verify that the document update matched a row. In a concurrent/out-of-band status conflict, the transaction could commit a DELETED operation while the document remained in another state.

The adapter now uses `UPDATE ... RETURNING doc_id` and raises before commit when no DELETING document row matches. The exception rolls back the preceding operation-state update in the same transaction. Added PostgreSQL integration test source `test_complete_deletion_rolls_back_operation_when_document_is_not_deleting`.

Code commit: `e2ece0ad57060b88fced551307067de9d06ca4f2`.
Test-source commit: `116558b45165487fd94c1d028c5939281b484e53`.

Validation remains NOT RUN / DEFERRED. No migration, database, test, build, CI, deployment or cloud operation was executed.


## QA-0016 follow-up — retry-state consistency / Bổ sung QA-0016 — tính nhất quán trạng thái retry

A second deletion-state gap was found in `fail_deletion()`: it could mark the operation RETRYABLE without locking and confirming that the associated document remained DELETING. The method now locks both operation and document rows, verifies the document state, and updates only a DELETING operation in the same transaction. A mismatch raises and leaves the operation unchanged.

Added PostgreSQL integration test source `test_fail_deletion_rejects_document_status_drift_without_mutating_operation`.

Code commit: `324d8ae30692e5771a0d9ad0bfed70ae01314a18`.
Test-source commit: `14454135c4a8d25075d8da5110b56bc6930e8b3d`.

Validation remains NOT RUN / DEFERRED.


## QA-0016 follow-up — authorized deletion replay and retry-state guard / Bổ sung QA-0016 — kiểm tra quyền replay và trạng thái retry

Source review found that `begin_deletion()` returned an existing operation (and could restart RETRYABLE) before rechecking the current caller's owner/admin authorization. The retry path also unconditionally rewrote the document status to DELETING, potentially reopening an operation after document-state drift.

The adapter now locks and reads the document on every same-key replay, rechecks owner/admin authorization, and enforces state consistency: DELETING/RETRYABLE operations require the document to remain DELETING; DELETED operations require the document to be DELETED. Retry transition is guarded by `state = 'RETRYABLE'` with RETURNING and no longer rewrites document status. Added PostgreSQL integration test source for unauthorized replay and retry-state drift; tests remain NOT RUN / DEFERRED.

Code commit: `d26a7ae35855d4364af108071add373698d79697`.
Test-source commit: `2e337648a869069a3d919c859ea4c6f7c5fd0f68`.

Không chạy unit/integration tests, migration, lint, type-check, build, CI hoặc runtime validation. F2.1/F2.3 vẫn IN PROGRESS; không có thay đổi production/cloud.


## QA-0017 source review — monotonic ACL fencing correction / Sửa fencing token đơn điệu
A method-level review found that `release_acl_sync_lease()` deleted the lease row. Because acquisition initializes a missing row with fencing token 1, deleting the row allowed a later worker to reacquire token 1 and potentially reuse a stale fencing value. The adapter now expires the matching lease row in place rather than deleting the monotonic counter; reacquisition increments the token. A PostgreSQL integration-test source covers release → new owner acquire → strictly greater fencing token and stale-owner release rejection. Tests remain NOT RUN / DEFERRED.
