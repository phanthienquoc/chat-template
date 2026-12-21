# RAG MVP implementation ledger

This ledger records task-level progress for the parallel implementation. The approved plan remains the source of scope and acceptance criteria. Task ownership is based on the numeric task ID in `docs/external/rag-mvp-plan.md`: Implementer 1 owns odd IDs; Implementer 2 owns even IDs.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 1.1 — JWT/JWKS middleware and TenantContext | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | RS256/JWKS validation, scope checks and authoritative TenantContext; validation remains deferred. |
| 1.3 — Internal Client Credentials | Implementer 1 | Blocked / incomplete | NOT RUN / DEFERRED | Depends on authorization-server and RFC 8707/resource-indicator decision; see ISSUE-0004. |
| 3.2 — PDF text-layer + OCR parser | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Text-layer extraction, OCR fallback for scanned pages, mixed-PDF handling and page metadata. |
| 3.3 — Structure-aware PDF chunker | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Preserves table blocks and numbered sections; configurable 400–800 token target and 12.5% overlap. |
| 5.1 — Semantic vs analytical router | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Accent-insensitive Vietnamese analytical intent patterns plus English patterns; semantic default. |
| 5.3 — Grounded generation and citations | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Evidence wrapped as untrusted data; citation output and optional reranking after ACL post-check. |
| 7.1 — MCP Streamable HTTP OAuth resource boundary | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | FastMCP Streamable HTTP host, JWT/JWKS validation, RFC 9728 metadata and session-manager lifespan. |
| 7.3 — Downstream server credentials | Implementer 1 | Blocked / incomplete | NOT RUN / DEFERRED | Depends on 1.3 Client Credentials integration; no credentials flow guessed. |
| 9.1 — CDK network/EKS foundations | Implementer 1 | Blocked / dependency pending | NOT RUN / DEFERRED | Waiting for approved infrastructure spike 0.5; no cloud resources changed. |
| 9.3 — Helm chart for services, Redis and eval CronJob | Implementer 1 | Partial implementation; acceptance pending | Helm lint/template NOT RUN; unit tests NOT RUN / DEFERRED | Chart/templates and staging values added; eval runner image/entrypoint and render validation remain outstanding. |
| 11.1 — OTel trace context and audit log | Implementer 1 | Partial implementation | Unit tests authored; NOT RUN / DEFERRED | W3C trace/request context and query audit wired; SDK/exporter and complete MCP/ACL/SQL audit coverage remain open; see ISSUE-0010. |
| 4.1 — CSV schema normalization and row serialization | Implementer 2 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added duplicate schema-source detection, strict CSV parsing, required-value validation, duplicate primary-key rejection, extra-cell rejection, UTF-8 handling, finite numeric validation and edge-case tests. |


| 4.2 — CSV row serialization, embedding and vector upsert | Implementer 2 | Already implemented in worker | Existing unit coverage authored; NOT RUN / DEFERRED | `RagIngestProcessor.process` serializes CSV rows, embeds in batches, adds sparse vectors and upserts tenant-namespaced records; `tests/unit/test_ingest_processor.py` contains CSV ingestion coverage. Verified by source inspection; no new implementation claimed. |
| 4.3 — PostgreSQL CSV dataset loading, masking and RLS | Implementer 2 | Implementation added; acceptance pending | Unit/contract tests authored; NOT RUN / DEFERRED; PostgreSQL integration pending | Transactional loader, generated table/view/policy identifiers, tenant+dataset RLS, typed columns, PII-masking view and registry upsert. See [ISSUE-0009](issues/ISSUE-0009-csv-relational-loader.md). |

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


## Implementer 1 — integration onto latest master (2026-12-22)

- Refreshed from current `master` commit `618fed19f0f1c9b39c01eb7cf634bd7bf873ce43` after the original feature branch was found 12 commits behind and diverged.
- The original PR #4 reported `mergeable: false`; created `feat/rag-mvp-implementer-1-latest` from latest master and reapplied only Implementer 1-owned paths.
- Preserved latest master `README.md`, `Makefile`, `package.json`, Implementer 2 code, and task 4.1–4.3 records. Added Implementer 1 task status rows without replacing the newer master ledger.
- Renumbered the OTel coverage issue to ISSUE-0010 because master already uses ISSUE-0007 for the active-index pointer.
- Unit tests remain **NOT RUN / DEFERRED**; no pass is claimed. No deployment, cloud, production or cluster changes.


## Implementer 2 — F4.3 continuation (2026-12-22)

- Re-inspected current `master` and recent commits before applying changes. Master advanced to `57b171d6f7ef9e745e031c6020cc08454df183d7` with Implementer 1 odd-task work; no overlapping source paths were changed by those commits.
- Applied Implementer 2 changes on a feature branch based on the post-Implementer-1 master tree; preserved the newer Implementer 1 task ledger rows and all their code.
- Added `CsvDatasetLoader` with validated typed CSV values, generated SQL identifiers, bound row values, transactional table/view/registry replacement, transaction advisory lock, tenant+dataset RLS, PII-masking view, and SELECT-only grant on the view.
- Added additive migration `002_csv_dataset_loader_security.sql` to grant required schema privileges and demote the local Compose `rag` login from superuser so FORCE RLS is effective.
- Wired the loader into CSV ingestion in the worker entrypoint; PDF ingestion and the read-only SQL adapter remain unchanged.
- Added unit, contract, and optional disposable-PostgreSQL integration tests for typed values, identifier injection, duplicate keys, tenant isolation, PII masking, rollback, and base-table privilege denial.
- Unit tests remain **NOT RUN / DEFERRED**. Static checks, type checks, lint, builds and PostgreSQL integration tests also remain **NOT RUN** because this session has no checked-out working tree or command runner.
- No workflow files or GitHub Actions settings were changed; Actions are not claimed disabled. No cloud, production, cluster, migration execution or deployment action was performed.
- F4.3 remains acceptance-pending until validation is run in a suitable environment.


## Run review — 2026-12-22 (Implementer 2 continuation)

- Re-inspected `master`, `feat/rag-mvp-code-first`, the task ledger, F4.3 plan, architecture document, CSV schema, worker processor, worker entrypoint, migration and read-only SQL adapter before changing files.
- `feat/rag-mvp-code-first` was one commit behind `master` at the time of the first inspection. The first implementation branch was created from that then-current master; subsequent master integration added three commits. Compared the branches and verified that those three master commits touched no F4.3 source files, but did update the shared task ledger. Created this rebased branch from latest `master` commit `57b171d6f7ef9e745e031c6020cc08454df183d7`, reapplied only the F4.3 paths, and preserved all Implementer 1 files and ledger entries.
- Implemented `services/ingest-worker/rag_ingest_worker/csv_dataset_loader.py`: validates and parses typed CSV rows; derives opaque server-side SQL identifiers from tenant/dataset hashes; parameterizes all row values; creates a tenant/dataset-scoped physical table and a separate read view; masks PII columns as typed NULLs; enables and forces RLS; filters the view by transaction-local `app.tenant_id` and `app.allowed_datasets`; grants `rag_readonly` access to the view only; and updates `csv_datasets` plus row data in one transaction.
- The explicit tenant/dataset predicate is also embedded in the read view so filtering remains effective even if a local database owner role bypasses RLS. The physical table is not granted to `rag_readonly`.
- Wired the loader into `RagIngestProcessor` and the worker entrypoint using `DATABASE_URL`; added the direct psycopg worker dependency. The CSV dataset identifier is the trusted document ID because the approved ingest context/event contracts do not carry a separate dataset ID.
- Added unit coverage for masking, RLS/view predicates, identifier injection resistance, duplicate primary keys, reserved columns, ACL delimiter validation, malformed CSV, PostgreSQL identifier truncation and transaction rollback. Added a PostgreSQL contract test for PII masking, cross-tenant isolation and denial of direct access to the physical table.
- Static source inspection completed, including SQL construction review and line-length inspection. No command runner or checked-out working tree is exposed by the connected GitHub capability; therefore Ruff, mypy, build and PostgreSQL contract execution were not run.
- Unit tests: **NOT RUN / DEFERRED**. Commands for later execution:
  - `uv run pytest tests/unit/test_csv_dataset_loader.py tests/unit/test_csv_serializer.py tests/unit/test_ingest_processor.py`
  - `RAG_TEST_DATABASE_URL=<non-production PostgreSQL URL with migration applied> uv run pytest tests/contract/test_csv_dataset_loader_postgres.py`
  - `uv run pytest`
  - `uv run ruff check services/ingest-worker/rag_ingest_worker tests/unit/test_csv_dataset_loader.py tests/contract/test_csv_dataset_loader_postgres.py`
  - `uv run mypy services/ingest-worker/rag_ingest_worker`
- The PostgreSQL contract test requires the initial schema migration and a test database role that can create the dataset table/view and grant view access. It runs only against a non-production database. No production/cloud database was accessed.
- GitHub Actions remain unverified/unchanged: no supported workflow-disable operation is exposed; no workflow file was deleted or altered and no run was triggered.
- No PR or merge created. F4.3 remains unchecked until the deferred unit and PostgreSQL contract tests plus static checks are run and reviewed. No deployment or production/cloud resource changes.
