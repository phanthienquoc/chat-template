# RAG MVP implementation ledger

This ledger records task-level progress for the parallel implementation. The approved plan remains the source of scope and acceptance criteria. Task ownership is based on the numeric task ID in `docs/external/rag-mvp-plan.md`: Implementer 1 owns odd IDs; Implementer 2 owns even IDs.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 4.1 — CSV schema normalization and row serialization | Implementer 2 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added duplicate schema-source detection, strict CSV parsing, required-value validation, duplicate primary-key rejection, extra-cell rejection, UTF-8 handling, finite numeric validation and edge-case tests. |


| 4.2 — CSV row serialization, embedding and vector upsert | Implementer 2 | Already implemented in worker | Existing unit coverage authored; NOT RUN / DEFERRED | `RagIngestProcessor.process` serializes CSV rows, embeds in batches, adds sparse vectors and upserts tenant-namespaced records; `tests/unit/test_ingest_processor.py` contains CSV ingestion coverage. Verified by source inspection; no new implementation claimed. |
| 4.3 — PostgreSQL CSV dataset loading, masking and RLS | Implementer 2 | Implementation added; runtime acceptance pending | Unit and PostgreSQL contract tests authored; NOT RUN / DEFERRED | Added transactional loader, per-tenant/dataset hashed tables, PII-masked tenant/dataset-filtered views, RLS, registry updates, least-privilege read grants and worker wiring. PostgreSQL contract verification remains pending. See [ISSUE-0009](issues/ISSUE-0009-csv-relational-loader.md). |

## Current run

- Branch: `feat/rag-mvp-code-first`
- Implementer: 2 (even task IDs only)
- Changes: `packages/rag-core/rag_core/chunking/csv.py`, `tests/unit/test_csv_serializer.py`
- Unit-test command to run later: `uv run pytest tests/unit/test_csv_serializer.py`
- Full unit-test command to run later: `uv run pytest`
- Unit-test execution: **NOT RUN / DEFERRED**, as explicitly requested.
- No static/type/lint/build validation was executed in this session because the connected GitHub interface provides repository file operations but no checked-out working tree or command runner.
- Latest inspected feature-branch head before this run: `9e751bfb67a69e2958dc694d08fa7386903fe71f` (commit list and recursive tree inspected before edits).
- Current run: confirmed F4.2 is already wired in `RagIngestProcessor` and covered by `tests/unit/test_ingest_processor.py`; recorded F4.3 as blocked in `docs/issues/ISSUE-0009-csv-relational-loader.md` because only a read-only SQL adapter exists and no safe write-side dataset loader/repository is present.
- GitHub Actions: recursive feature-branch tree contains no `.github/workflows` directory. The connected GitHub fetch interface rejects Actions workflow/permissions endpoints, and the available GitHub connector actions expose no workflow-disable operation. Existing blocker `docs/issues/ISSUE-0002-github-actions-disable-unavailable.md` remains applicable; Actions are **not claimed disabled**.
- No source code was changed in this run; only task/issue Markdown records were updated. No unit tests, static checks, builds or deployments were run.
- No merge or deployment performed. Merge remains gated on full unit tests and required validation evidence.
- The repository did not contain a separate task-ledger file before this run; this file now records only work directly verified in this run. Other task statuses remain unclaimed until inspected and recorded.


## Run review — 2026-12-22

- Inspected branch history before any proposed changes. Current feature-branch HEAD is `0ff9575e31f9fa1ae9c0624876e41af18a08dc5c`; recent commits are ledger/issue documentation commits, not new F4.3 implementation. The earlier ledger note naming `9e751bfb67a69e2958dc694d08fa7386903fe71f` as the latest inspected head is stale and is superseded by this verified HEAD.
- Re-read the approved F4.3 task definition: tenant/dataset PostgreSQL loading, PII-masking view, and RLS; F4.3 depends on F4.1 and can run alongside F4.2. Re-read the current CSV schema, ingestion processor, worker package manifest, migration, and read-only SQL adapter.
- Confirmed the current worker package has no direct PostgreSQL driver dependency or CSV relational loader. The existing SQL adapter is explicitly read-only. Migration has a tenant-RLS-protected `csv_datasets` registry but no transactional loader/table/view creation path. F4.3 remains incomplete; no unsafe dynamic SQL shortcut was introduced.
- The feature-branch root listing contains no `.github` entry. GitHub Actions workflow listing was rejected by the connected fetch interface (HTTP 400, endpoint not allowed); no available GitHub connector action exposes workflow disable. Actions are not claimed disabled.
- No source files changed in this run. No unit tests, static checks, type checks, lint, builds, or deployments were run. Unit tests remain **NOT RUN / DEFERRED**.
- Next action: implement the dedicated write-side CSV dataset loader in the F4-owned ingest-worker boundary after confirming the approved architecture's exact SQL type, masked-view, grant, and table naming rules; add F4.3-specific unit/contract coverage without executing it. Keep F4.3 unchecked until acceptance evidence exists.


## Run review — 2026-12-22 (Implementer 2 continuation)

- Re-inspected `master`, `feat/rag-mvp-code-first`, the task ledger, F4.3 plan, architecture document, CSV schema, worker processor, worker entrypoint, migration and read-only SQL adapter before changing files.
- `feat/rag-mvp-code-first` was one commit behind `master` and had no unique commits relative to it. Created isolated branch `feat/implementer-2-f4-3-csv-loader` from current `master` to avoid building on the stale base; did not modify the other branch.
- Implemented `services/ingest-worker/rag_ingest_worker/csv_dataset_loader.py`: validates and parses typed CSV rows; derives opaque server-side SQL identifiers from tenant/dataset hashes; parameterizes all row values; creates a tenant/dataset-scoped physical table and a separate read view; masks PII columns as typed NULLs; enables and forces RLS; filters the view by transaction-local `app.tenant_id` and `app.allowed_datasets`; grants `rag_readonly` access to the view only; and updates `csv_datasets` plus row data in one transaction.
- Wired the loader into `RagIngestProcessor` and the worker entrypoint using `DATABASE_URL`; added the direct psycopg worker dependency. The CSV dataset identifier is the trusted document ID because the approved ingest context/event contracts do not carry a separate dataset ID.
- Added unit coverage for masking, RLS/view predicates, identifier injection resistance, duplicate primary keys, reserved columns, ACL delimiter validation and transaction rollback. Added a PostgreSQL contract test for PII masking, cross-tenant isolation and denial of direct access to the physical table.
- Static source inspection completed, including SQL construction review and line-length inspection. No command runner or checked-out working tree is exposed by the connected GitHub capability; therefore Ruff, mypy, build and PostgreSQL contract execution were not run.
- Unit tests: **NOT RUN / DEFERRED**. Commands for later execution:
  - `uv run pytest tests/unit/test_csv_dataset_loader.py tests/unit/test_csv_serializer.py tests/unit/test_ingest_processor.py`
  - `RAG_TEST_DATABASE_URL=<non-production PostgreSQL URL with migration applied> uv run pytest tests/contract/test_csv_dataset_loader_postgres.py`
  - `uv run pytest`
  - `uv run ruff check services/ingest-worker/rag_ingest_worker tests/unit/test_csv_dataset_loader.py tests/contract/test_csv_dataset_loader_postgres.py`
  - `uv run mypy services/ingest-worker/rag_ingest_worker`
- The PostgreSQL contract test requires a database with migration `001_initial_schema.sql` applied and a role that can create the dataset table/view and grant view access. The contract test itself switches to `rag_readonly` when checking read behavior. No production/cloud database was accessed.
- GitHub Actions remain unverified/unchanged: no supported workflow-disable operation is exposed; no workflow file was deleted or altered and no run was triggered.
- No PR or merge created. F4.3 remains unchecked until the deferred unit and PostgreSQL contract tests plus static checks are run and reviewed. No deployment or production/cloud resource changes.
