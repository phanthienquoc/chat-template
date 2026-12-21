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
