# ISSUE-0007 — Active index pointer is not yet persisted per tenant

- **Status:** Open
- **Severity:** Medium
- **Affected area:** F5 retrieval and index version management

## Observation

The query service filters Pinecone records by `index_version` and includes the active index in cache keys. The current runnable query entrypoint reads `ACTIVE_INDEX` from environment configuration, while doc-service ingest context currently assigns `v1`. The approved design requires the active index/version pointer to be stored in Postgres per tenant.

## Required work

1. Add repository methods to read and atomically update tenant `active_index`.
2. Resolve the active index from the authenticated tenant on every query request (with a bounded cache).
3. Pass the same resolved version to ingestion context and Pinecone metadata.
4. Add tests for tenant-specific active indexes, cache invalidation and cutover consistency.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §6.

- The tenants table already contains active_index. **Implementer 1 owns the query-side odd task**: resolve the pointer from the authenticated tenant in PostgreSQL per request (or a bounded cache keyed/invalidate by tenant index version).
- **Implementer 1 owns the doc-service/ingest context integration** with F2.1: ingestion must receive the same tenant-specific index pointer. Do not use one process-wide ACTIVE_INDEX for multi-tenant runtime.
- Environment ACTIVE_INDEX is permitted only as an isolated test fallback. This is an implementation task, not an external dependency; proceed using the existing tenants.active_index column.
- Keep open until runtime query and ingest paths use the same durable tenant pointer.


## Task ownership correction — F5.4 / Đính chính phân công task — F5.4

The approved plan §2.2 defines task 5.4 as SSE `/v1/query` plus cache key `principal_hash`, `acl_version`, `active_index`; task 5.4 is even and belongs to **Implementer 2**, not Implementer 1. Implementer 1 owns the F2.1 repository methods that persist/read tenant active_index (already present on PR #30). Implementer 2 owns query-side tenant active-index resolution, cache-key integration and consistency with the ingestion index version.

Plan §2.2 quy định task 5.4 là SSE `/v1/query` và cache key gồm `principal_hash`, `acl_version`, `active_index`; task 5.4 là task chẵn, thuộc **Implementer 2**, không phải Implementer 1. Implementer 1 chỉ sở hữu repository F2.1 để lưu/đọc active_index theo tenant (đã có trên PR #30). Implementer 2 sở hữu query-side resolution, cache key và consistency với index version khi ingestion.

No environment is available. Continue source/interface and test-source implementation only; do not execute validation or runtime commands. See [QA-0008](../qas/QA-0008-code-only-implementation-coordination.md).


## SA task allocation — F5.4 query-side owner / Phân công SA — owner phía query F5.4

Implementer 1 owns only F2.1 repository persistence/read of tenant `active_index`. Implementer 2 owns query-side resolution, SSE and cache integration under F5.4. I2's next isolated branch is `feat/rag-mvp-even-f5-4-query-sse`, created from PR #30 head `82ee291435566d50e9242fcddcc59d246ce462e9` so it can consume the shared repository port without touching I1's doc-service files.

Acceptance: resolve active index per tenant/request (no process-global pointer); include principal_hash, tenant acl_version and active_index in cache identity; invalidate naturally when any component changes; preserve authoritative ACL post-check. Tests are authored only; validation **NOT RUN / DEFERRED**.


## QA-0010 decision — query-side projection / Quyết định QA-0010 — projection phía query

The old mixed branch contains a working-shape `TenantConfigStore` read path and tenant-specific index tests. Keep `TenantConfigStore` only as a read-only query-side projection over the same `tenants.active_index` row; it is not a second repository or source of truth. The sole write-side remains `DocumentRepository.set_active_index()` (I1/F2.1). The projection must use `rag_readonly`, transaction-local `app.tenant_id` and RLS, and production query-api must fail closed if the projection or tenant index is missing. Static environment fallback is test-only. See [QA-0010](../qas/QA-0010-f5-4-active-index-streaming-contract.md).


## Implementer 2 progress — 2026-12-22 / Tiến độ Implementer 2 — 2026-12-22

- F5.4 query-side read projection is implemented in feat/rag-mvp-even-f5-4-query-sse-fresh as `TenantConfigStore` plus `PostgresTenantConfigStore`.
- The adapter reads the existing `tenants.active_index` row only, sets transaction-local `app.tenant_id`, uses `rag_readonly`, and runs a read-only transaction. It does not write or create a second source of truth.
- Query service resolves the index per request and includes it in cache identity; missing tenant index fails closed. The active index is applied through a per-request retriever copy, avoiding shared mutable process state.
- I1/F2.1 remains sole write-side owner. Tests are authored but **NOT RUN / DEFERRED** due no runnable environment.
