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

## PR #30 transactional outbox and ACL progress — 2026-12-22 / Tiến độ transactional outbox và ACL PR #30

**Material implementation / Implementation thực chất**
- A fresh branch from the latest inspected master carries forward the reviewed F2.1 shared port, migration 003 and prior PostgreSQL core adapter; the old PR #29 branch was not force-pushed or overwritten.
- `PostgresDocumentRepository.complete_upload()` validates persisted version identity/size/checksum inputs, binds the S3 URI to the stored object key, takes a transaction-scoped advisory lock on the deterministic idempotency key, then inserts/reuses the job and inserts `document.ingest.requested` outbox payload in the same transaction as QUEUED status. The caller must verify S3 HEAD/checksum before calling; queue publish remains post-commit.
- `update_acl()` locks the document/ACL row, authorizes owner or tenant admin, updates ACL and per-document `acl_revision`, increments tenant-wide `acl_version`, and inserts `document.acl.sync.requested` outbox event atomically.
- `set_principal_groups()`, `resolve_acl()` and `can_access()` now use durable tenant-RLS rows; group changes increment tenant `acl_version`.
- Added PostgreSQL integration test source for idempotent completion, job/outbox atomicity, ACL revision/epoch/outbox, group resolution/access and unauthorized mutation.

**Still incomplete / Vẫn chưa hoàn tất**
- Deletion lifecycle, trusted deletion context and atomic CSV cleanup.
- Production `build_app()`/`DocumentService` injection and replacement of all in-memory production state.
- Full rollback, concurrency, RLS and ownership behavioral coverage.

**Validation / Kiểm chứng**
- Unit/contract/PostgreSQL integration tests: **NOT RUN / DEFERRED**.
- Exact commands for later: `uv run pytest tests/integration/test_document_repository_postgres.py`; `uv run pytest tests/contracts/test_document_repository_contract.py`; later `uv run pytest`.
- No migrations, static/type/lint/build, GitHub Actions, deployment, production or cloud operations were executed.
### PR #30 follow-on: outbox dispatch and ACL lease — 2026-12-22 / Bổ sung outbox dispatch và ACL lease

- Added tenant-RLS `claim_outbox()` with `FOR UPDATE SKIP LOCKED`, bounded limit/lease, owner identity and attempt increment.
- `mark_outbox_delivered()` and `release_outbox()` require matching tenant + current worker + unexpired lease; stale/wrong workers cannot ack or release another worker's claim.
- Added `acquire_acl_sync_lease()`, `renew_acl_sync_lease()`, `validate_acl_sync_lease()` and `release_acl_sync_lease()` with monotonic fencing token. Same-owner renewal retains a live token; expired/reassigned ownership advances the token. Validation returns the current document ACL revision only for the current unexpired owner/fence.
- Added integration test source for outbox reclaim/ownership and ACL lease fencing/stale-owner rejection.
- Remaining: deletion methods/context/CSV atomic cleanup; production app/service injection; additional rollback/RLS/concurrency coverage. Tests NOT RUN / DEFERRED.