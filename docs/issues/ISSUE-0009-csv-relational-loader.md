# ISSUE-0009 — CSV relational loader implementation and validation

- **Status:** Implementation added; validation pending
- **Severity:** High until database integration evidence is available
- **Affected task:** F4.3 (Implementer 2)
- **Branch:** `feat/rag-mvp-even-f4-3`

## Implementation added

- Added a dedicated asynchronous PostgreSQL CSV dataset loader; the read-only query adapter remains unchanged.
- CSV schema and rows are validated before opening the database connection.
- Dataset table, masked view, tenant/dataset RLS policy and registry update are created in one transaction.
- Dataset table/view/policy identifiers are generated from a SHA-256 digest of trusted tenant and dataset IDs; SQL values use bound parameters.
- Raw PII is retained only in the base table; the granted view replaces PII columns with typed NULLs and the read-only role receives SELECT on the view, not the base table.
- Dataset replacement is serialized with a transaction-scoped advisory lock; transactional DDL and registry upsert provide rollback on failure.
- Local Compose's `rag` login is demoted from superuser so FORCE ROW LEVEL SECURITY is meaningful; schema CREATE is granted for the loader.

## Validation

- Unit and contract tests were added for typed values, invalid types, date normalization, deterministic identifiers, reserved column names, loader wiring and role hardening.
- Unit tests: **NOT RUN / DEFERRED** by user instruction.
- Static checks, type checks, lint, builds and PostgreSQL integration checks: **NOT RUN**; this session has GitHub repository file/commit access but no checked-out working tree or command runner.

## Remaining verification

Run `uv run pytest tests/unit/test_csv_dataset_loader.py tests/unit/test_ingest_processor.py tests/contracts/test_csv_dataset_migration.py`, then `uv run pytest`, `uv run --all-packages ruff check .`, `uv run --all-packages mypy packages services jobs`, and a disposable PostgreSQL integration test covering tenant isolation, PII masking, rollback, duplicate keys and identifier injection. Keep F4.3 pending until those checks have real evidence.
