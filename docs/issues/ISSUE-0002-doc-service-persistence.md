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

## Implementer 1 adapter progress — 2026-12-22 / Tiến độ adapter Implementer 1 — 2026-12-22

A fresh branch was created from the then-current master after confirming the earlier PR #27 branch had diverged. The reviewed QA-0005 shared port and additive migration 003 were carried forward without changing master.

**Concrete source implementation added / Đã bổ sung implementation source cụ thể:**
- Added services/doc-service/rag_doc_service/postgres_repository.py with transaction-local app.tenant_id for every operation implemented in this slice.
- Implemented atomic document + document-version + initial owner-ACL creation in one PostgreSQL transaction.
- Implemented tenant-scoped document/status/ingest-context reads, status compare-and-set, tenant active-index get/set, and full-key chunk-manifest read/write with empty/duplicate ID rejection.
- Added the psycopg[binary] direct doc-service dependency.
- Extended migration 003 with DML grants for the constrained rag application role; FORCE RLS remains enabled.
- Added disposable-PostgreSQL integration test source for atomic creation, tenant isolation, status CAS and manifest constraints.

**Acceptance still open / Chưa nghiệm thu:**
- The adapter is a deliberately partial implementation of the shared port. Transactional complete_upload + job/outbox, ACL mutation + both revision increments + outbox, distributed lease operations, deletion lifecycle/context/CSV cleanup and principal-group persistence are not implemented in this slice.
- DocumentService and production build_app() are not yet wired to this adapter. The in-memory service state remains in current production code.
- Do not mark F2.1/F2.3 complete; task ledger remains unchecked.

**Validation / Kiểm chứng:** Unit and integration tests NOT RUN / DEFERRED. Intended focused command: uv run pytest tests/integration/test_document_repository_postgres.py; contract command: uv run pytest tests/contracts/test_document_repository_contract.py; later full suite: uv run pytest. No migration, static check, type check, lint or build was run. No database, production, cloud or deployment resource was touched.
