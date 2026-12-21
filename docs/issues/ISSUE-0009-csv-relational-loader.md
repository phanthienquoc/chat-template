# ISSUE-0009 — PostgreSQL CSV loader validation pending

- **Status:** In progress — implementation added, acceptance evidence pending
- **Severity:** High
- **Affected task:** F4.3 (Implementer 2)
- **Implementation branch:** `feat/implementer-2-f4-3-csv-loader`

## Reproduction / evidence before implementation

The approved plan requires CSV rows to be loaded into tenant-scoped PostgreSQL dataset tables with masked views and RLS. The existing migration defined the `csv_datasets` registry and tenant RLS, while `PostgresSqlStore.fetch_readonly` deliberately opened read-only transactions. There was no write-side dataset loader/repository.

## Changes made

- Added `services/ingest-worker/rag_ingest_worker/csv_dataset_loader.py` with typed CSV parsing, parameterized row writes, server-generated hashed identifiers, transactional table/view/registry updates, and rollback on failure.
- Added a separate read view with PII columns masked as typed NULLs. The view itself filters by transaction-local `app.tenant_id` and `app.allowed_datasets`; the underlying table also enables and forces RLS. The explicit view predicate ensures tenant/dataset filtering remains effective even when a local database owner role bypasses RLS.
- Granted `rag_readonly` SELECT on the view only; the physical table is not granted to that role.
- Wired the loader into `RagIngestProcessor` and the worker entrypoint; `DATABASE_URL` is required for the configured worker.
- Added unit tests for PII masking, RLS/view predicates, identifier injection resistance, duplicate keys, reserved columns, ACL delimiter validation and transactional rollback.
- Added a PostgreSQL contract test for masked PII, cross-tenant isolation and denial of direct access to the physical table.

## Remaining validation / impact

F4.3 is not yet marked complete. Unit tests and PostgreSQL contract tests have **NOT RUN / DEFERRED** per the explicit instruction. Ruff, mypy and build/type checks have also not run because this GitHub connection exposes remote file operations but no checked-out working tree or command runner. No tests are claimed to pass.

## Commands to run later

```bash
uv run pytest tests/unit/test_csv_dataset_loader.py tests/unit/test_csv_serializer.py tests/unit/test_ingest_processor.py
RAG_TEST_DATABASE_URL=<non-production PostgreSQL URL with migration applied> uv run pytest tests/contract/test_csv_dataset_loader_postgres.py
uv run pytest
uv run ruff check services/ingest-worker/rag_ingest_worker tests/unit/test_csv_dataset_loader.py tests/contract/test_csv_dataset_loader_postgres.py
uv run mypy services/ingest-worker/rag_ingest_worker
```

The PostgreSQL contract test requires the initial schema migration and a test database role with permission to create the dataset table/view and grant view access. It uses a non-production database only; no production/cloud database was accessed.

## Next action

Run the deferred tests and static checks in an isolated non-production environment, resolve any failures, inspect the resulting SQL plans/permissions, then update the task ledger. Keep F4.3 open and do not merge while required validation remains deferred.
