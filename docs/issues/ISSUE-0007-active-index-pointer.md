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
