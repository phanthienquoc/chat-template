# RAG MVP implementation ledger

The approved architecture, interface and infrastructure documents in `docs/external/` remain the source of truth. Implementer 1 owns odd-numbered task IDs; Implementer 2 owns even-numbered task IDs.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 1.1 — JWT/JWKS middleware and TenantContext | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Existing verifier validates RS256, issuer, audience, expiry and required claims; FastAPI dependency enforces bearer auth and scopes. |
| 1.3 — Internal Client Credentials | Implementer 1 | Blocked / not complete | NOT RUN / DEFERRED | Authorization-server decision from task 0.3 and token endpoint/resource-indicator compatibility remain unresolved; tracked in ISSUE-0004. |
| 3.2 — PDF text-layer + OCR parser | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Handles text-only, scanned and mixed PDFs; validates OCR page range, duplicates and completeness; preserves document/page/section metadata. |
| 3.3 — Structure-aware PDF chunker | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Preserves table blocks and numbered sections; configurable 400–800 token target and 12.5% overlap; tokenizer injectable. |
| 4.1 — CSV schema normalization and row serialization | Implementer 2 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added duplicate schema-source detection, strict CSV parsing, required-value validation, duplicate primary-key rejection, extra-cell rejection, UTF-8 handling, finite numeric validation and edge-case tests. |
| 5.1 — Semantic vs analytical router | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added accent-insensitive Vietnamese analytical intent patterns while retaining English patterns and semantic-by-default behavior. |
| 5.3 — Rerank, grounded generation and citations | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Query service wraps source content in `untrusted_data`, asks the LLM to answer only from evidence, and returns citations; retriever applies optional reranking after ACL post-check. |
| 7.1 — MCP Streamable HTTP OAuth resource boundary | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Added configured FastMCP Streamable HTTP entrypoint, shared JWT/JWKS verifier, RFC 9728 metadata, bearer challenge, scope gate and host-owned SDK session-manager lifespan. MCP tool/resource/prompt registration remains task 7.2. |
| 9.3 — Helm chart for four services, Redis and eval CronJob | Implementer 1 | Partial implementation; acceptance pending | Helm lint/template NOT RUN; unit tests NOT RUN / DEFERRED | Chart, values, service/deployment templates and opt-in eval CronJob added. Eval runner entrypoint/image and rendering validation remain outstanding. |

## Implementer 1 — current run (2026-12-22)

- Branch: `feat/rag-pdf-parser-implementer-1`.
- Refreshed the branch head and inspected the task ledger, approved plan, architecture, current router, query service, retriever, JWT verifier, MCP service and existing tests before edits.
- Task 5.1: updated `packages/rag-core/rag_core/retrieval/router.py` with Unicode diacritic normalization and Vietnamese aggregate/grouping/count/trend phrases. Added cases in `tests/unit/test_query_router.py`.
- Task 5.3: inspected existing query service and retriever implementation; grounded prompt, citation output and optional reranking are present. No changes made to the shared retriever implementation.
- Task 7.1: added `services/mcp-server/rag_mcp_server/app.py`, package exports, and `services/mcp-server/tests/test_auth.py`. Added `rag-core` as an explicit workspace dependency. The app factory mounts the official MCP SDK ASGI app supplied by the caller and protects it with verified bearer tokens; concrete FastMCP startup/configuration remains outstanding.
- Unit-test commands for later validation:
  - `uv run pytest tests/unit/test_query_router.py`
  - `uv run pytest tests/unit/test_query_service.py`
  - `uv run pytest services/mcp-server/tests/test_auth.py`
  - `uv run pytest`
- Unit-test execution: **NOT RUN / DEFERRED**. No tests were executed.
- Ruff, mypy and build were not run because the connected GitHub integration exposes repository file operations but no checked-out working tree or command runner.
- GitHub Actions inspection: recursive repository trees for `master`, `feat/rag-mvp-code-first` and this branch contain no `.github/workflows/` paths. There are currently no workflow files in those refs to disable. The connected GitHub tool catalog still exposes no workflow-disable mutation; no claim is made that a workflow-disable API was called.
- ISSUE-0004 remains open for unresolved OAuth server/client-credentials integration; ISSUE-0002 remains open because repository-level Actions settings cannot be toggled through the connected tool, although no workflow definitions were found in inspected refs.
- No PR or merge created. Unit tests and required validation remain unverified; merge gate stays closed.
- No deployment, cloud, infrastructure or production resources were touched.


## Implementer 1 — current run (2026-12-22)

- Refreshed branch refs and recent repository commits before editing. Current feature branch remains `feat/rag-pdf-parser-implementer-1`; changes are isolated from master.
- Re-read the approved plan, architecture, task ledger, MCP service files and existing auth tests.
- Task 7.1: added `services/mcp-server/rag_mcp_server/main.py` with required OAuth issuer/JWKS/resource configuration, shared JWT verifier, official FastMCP Streamable HTTP app and stateless HTTP mode.
- Task 7.1: updated the FastAPI host factory to own the MCP SDK session-manager lifespan, protect the SDK app with bearer auth, preserve the public RFC 9728 metadata route and mount the SDK's existing `/mcp` route without producing `/mcp/mcp`.
- Task 7.1 tests: updated auth tests for required session manager and added lifecycle startup/shutdown coverage. Tests are authored but **NOT RUN / DEFERRED**.
- Exact deferred unit-test command: `uv run pytest services/mcp-server/tests/test_auth.py`. Full later suite: `uv run pytest`.
- Static checks/build were not run: connected GitHub operations provide repository reads/writes but no checked-out worktree or command runner. No static validation is claimed.
- Task 1.3 remains blocked on the approved task 0.3 authorization-server/resource-indicator decision; no Client Credentials behavior was guessed or implemented.
- Task 7.2 is even-numbered and belongs to Implementer 2; it was not touched. Task 7.3 is odd-numbered but depends on blocked task 1.3, so it remains deferred. Task 9.1 is odd-numbered but depends on unresolved spike 0.5; task 11.1 is an independent odd-numbered candidate for a later run. No even-numbered task files were changed.
- No PR or merge created; unit tests remain deferred. No deployment, production, cloud or infrastructure resources touched.


## Implementer 1 — current run (2026-12-22, Helm task 9.3)

- Re-checked repository metadata, branch refs, latest commits, the approved MVP plan, task ledger, service entrypoints and service settings before editing.
- Continued on the dedicated branch `feat/rag-pdf-parser-implementer-1`; no other repository or production/cloud resource was touched.
- Task 9.3: added the `deploy/helm/rag-platform` chart with configurable Deployments for doc-service, query-api, mcp-server and ingest-worker; ClusterIP services for HTTP services; a single Redis Deployment/Service; a service account; staging values; and an opt-in evaluation CronJob.
- The eval CronJob defaults to disabled because `jobs/eval-runner` currently has no runnable module entrypoint/image. Staging values keep it disabled until that artifact is published. Do not mark task 9.3 accepted until the eval runner integration, chart rendering and Kubernetes manifest checks are verified.
- Chart documentation records the exact non-deploy validation commands: `helm lint deploy/helm/rag-platform` and `helm template rag-platform deploy/helm/rag-platform -f deploy/helm/rag-platform/values-stg.yaml`.
- Unit tests: **NOT RUN / DEFERRED** (per instruction). Helm lint/template were not executed because the connected GitHub integration has no checked-out working tree or command runner. No static validation is claimed.
- Task 1.3 remains blocked on the task 0.3 authorization-server/resource-indicator decision (ISSUE-0004). Task 7.3 remains dependent on 1.3. No even-numbered task was edited.
- GitHub Actions: inspected `GET /repos/phanthienquoc/chat-template/actions/workflows?per_page=100` and repository trees. The connected GitHub fetch operation is read-only; no workflow-disable mutation is exposed. No workflows were found in the inspected feature/master trees, and Actions are not claimed disabled. Existing blocker ISSUE-0002 remains.
- No PR or merge created. Unit tests are deferred and Helm validation is outstanding, so the merge gate remains closed.



## Implementer 1 — current run (2026-12-22, task 11.1 observability)

- Re-inspected branch refs, latest branch commit, full task ledger, approved MVP plan, architecture §9.4, current service app factories, MCP ASGI host, query service entrypoint, and existing tests before edits. Work remains on `feat/rag-pdf-parser-implementer-1`.
- Added `packages/rag-core/rag_core/observability.py`: request-scoped context using `contextvars`, W3C `traceparent` validation, request ID validation/generation, response header propagation, HTTPX downstream request hook, and structured audit event records containing `tenant_id`, `user_id`, `tool_name`, `doc_ids`, optional SQL fingerprint, status, request ID, trace ID and timestamp. Raw SQL, prompts and tokens are excluded.
- Wired request context middleware into doc-service, query-api and MCP FastAPI hosts. Query-api emits a structured audit event for successful query responses; query-api's shared HTTPX client forwards request/trace headers to downstream HTTP calls.
- Added `tests/unit/test_observability.py` covering W3C header validation, generated IDs, ASGI context lifecycle, response propagation, HTTPX propagation, audit payload and invalid audit data.
- Task 11.1 remains **PARTIAL**, not accepted: W3C trace context propagation and structured audit logging are implemented, but OpenTelemetry SDK/exporter spans and complete audit emission for MCP tools, doc-service ACL/document mutations, and SQL execution have not yet been integrated. Tracked in ISSUE-0007.
- Deferred tests: `uv run pytest tests/unit/test_observability.py`, `uv run pytest`. Unit tests are **NOT RUN / DEFERRED**. No Ruff, mypy or build command was run; GitHub connector provides repository file operations but no working tree/command runner.
- GitHub Actions: current feature tree contains no `.github/workflows/` paths. GitHub's published REST API documents `PUT /repos/{owner}/{repo}/actions/workflows/{workflow_id}/disable` and requires repository Actions: write; the connected tool catalog exposes no disable mutation and its fetch action is read-only/allowlisted. Actions are **not claimed disabled**; ISSUE-0002 remains open.
- No even-numbered task files were intentionally changed. No PR or merge created; test and required validation gates remain closed. No production/cloud resource or deployment operation performed.
