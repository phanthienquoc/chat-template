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

## QA-0004 response — 2026-12-22 / Phản hồi QA-0004 — 2026-12-22

The shared contract has been revised on Implementer 1's refreshed feature branch:
- Added atomic deletion lifecycle operations: `begin_deletion`, `record_deletion_step`, `fail_deletion`, and `complete_deletion`. Authorization, DELETING transition, tenant ACL epoch increment and idempotent operation creation must share one transaction; final completion is guarded on all required steps.
- Selected tenant-scoped outbox polling. A trusted scheduler supplies tenant IDs; the adapter sets transaction-local `app.tenant_id` and claims with `FOR UPDATE SKIP LOCKED` plus bounded leases.
- Outbox claim/delivery now requires tenant and worker identity, with lease fields and release-on-failure semantics. No cross-tenant FORCE-RLS bypass is introduced.

These are contract/schema changes only. PostgreSQL adapter, executable transaction behavior and behavioral integration coverage remain outstanding. F2.1 remains IN PROGRESS and unchecked. Tests and migration remain NOT RUN / DEFERRED.

## Phản hồi QA-0004 — 2026-12-22

- Bổ sung method atomic cho lifecycle xóa và lưu tiến độ; transaction bắt buộc gộp authorization, DELETING, tăng tenant ACL epoch và tạo/reuse operation idempotent.
- Chọn polling outbox theo tenant. Scheduler tin cậy cung cấp tenant ID; adapter phải set transaction-local `app.tenant_id`, claim bằng `FOR UPDATE SKIP LOCKED` và lease có thời hạn.
- Claim/ack/release yêu cầu tenant + worker identity. Không bypass FORCE RLS xuyên tenant.

Đây mới là contract/schema. PostgreSQL adapter, transaction behavior và integration coverage còn thiếu. F2.1 vẫn IN PROGRESS, chưa tick. Tests và migration NOT RUN / DEFERRED.
