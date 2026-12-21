# ISSUE-0009 — CSV relational loader and dataset security boundary missing

- **Status:** Open
- **Severity:** High
- **Affected task:** F4.3 (Implementer 2)
- **Branch:** `feat/rag-mvp-code-first`

## Reproduction / evidence

The approved plan requires CSV rows to be loaded into tenant-scoped PostgreSQL dataset tables with masked views and RLS. The current repository has a `csv_datasets` registry table and tenant RLS policy in `packages/rag-contracts/migrations/001_initial_schema.sql`, and a read-only query adapter in `packages/rag-clients/rag_clients/sql_store/postgres.py`. It does not expose a CSV dataset writer/loader or a transactional repository for registering dataset metadata and loading rows.

The existing `PostgresSqlStore.fetch_readonly` deliberately starts a read-only transaction and cannot be reused for ingestion writes.

## Impact

F4.3 acceptance is not met. CSV semantic indexing can run, but analytical CSV queries do not have a trustworthy, durable dataset table/registry and masking boundary to resolve from.

## Attempts

- Inspected the current feature-branch tree, schema migration, SQL store and CSV ingestion processor.
- Confirmed the existing read-only adapter is not an ingestion API.
- Did not introduce dynamic table writes without a dedicated safe identifier/transaction design.

## Next action

Implement a dedicated write-side CSV dataset repository/loader using server-generated identifiers, parameterized row values, transactional registry updates, explicit masked-view creation, tenant RLS, and least-privilege grants. Add contract and integration tests for tenant isolation, PII masking, duplicate keys, rollback and identifier injection. Unit tests remain NOT RUN / DEFERRED per project instruction.
