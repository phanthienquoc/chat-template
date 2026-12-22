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

## QA-0005 shared-contract follow-up — 2026-12-22

Implementer 1 added the missing shared deletion-context/atomic-CSV-cleanup methods and the RLS-protected cross-replica ACL-sync lease/fencing contract in the current F2.1 candidate branch. The deletion idempotency contract explicitly binds a tenant-scoped key to one document and requires conflict on cross-document reuse.

This is contract/schema progress only. PostgreSQL adapter behavior, production injection and behavioral PostgreSQL coverage remain open. Tests/migration execution is NOT RUN / DEFERRED.
