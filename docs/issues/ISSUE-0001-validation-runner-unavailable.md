# ISSUE-0001 — Local implementation and test runner unavailable

- **Status:** Open
- **Severity:** Environment / validation
- **Detected:** 2026-12-21
- **Repository:** `phanthienquoc/chat-template`
- **Branch:** `feat/rag-mvp-code-first`
- **Scope:** RAG MVP implementation

## Observation

The repository is accessible through the GitHub integration, but the current execution session cannot clone or check out the repository. A previous `git clone` attempt failed because the runtime could not resolve `github.com`. The available GitHub integration can read and write repository files, but it does not provide a shell in the repository to run project commands.

The repository currently contains the six source documents under `docs/external/`; no application or infrastructure code, package manifests, or CI workflows were found at the repository root.

## Impact

- Cannot yet run `uv run pytest`, Ruff, mypy, CDK tests/synth, Helm rendering, Docker Compose smoke tests, or a full-repository unit-test suite in this session.
- Cannot claim tests passed or safely merge code based on unexecuted checks.
- Code authoring and incremental commits through GitHub remain possible; this issue must not be treated as a reason to abandon implementation.

## Resolution path

1. Continue implementing against the approved interface and infrastructure documents on `feat/rag-mvp-code-first`.
2. Add repository CI that runs the canonical validation commands once the project scaffold exists.
3. Use actual GitHub Actions results as test evidence where available; inspect failed job logs and fix failures.
4. Keep this issue open until a working runner is available and the complete required validation suite passes.
5. Create and merge the PR into `master` only after the full suite reports success. If validation remains unavailable, do not merge.

## Guardrails

- No deployment, cloud provisioning, production migration, cluster mutation, or release action.
- Do not modify `platform-infra` issue #2041; it is reference context only.
- Do not stop the existing implementation schedules because of this issue.
- Record additional implementation blockers as separate Markdown issue files under `docs/issues/` and continue independent work.


## Update — GitHub Actions CI added (2026-12-21)

Added `.github/workflows/unit-tests.yml` with separate Python and infrastructure jobs plus a required aggregate gate. The workflow runs on pushes to the working branch patterns, pull requests targeting `main`/`master`, and manual dispatch.

Added root `package.json` scripts:
- `test:unit`: full Python pytest suite via uv
- `test:unit:infra`: CDK infrastructure unit suite
- `test:unit:all`: both suites
- `lint`, `typecheck`, and `validate`

**Remaining blocker:** the repo still has no `pyproject.toml`, `uv.lock`, `infra/package.json`, or `infra/package-lock.json`. The workflow therefore intentionally fails fast with a clear message until those manifests are authored. No test result is claimed by this commit. The workflow uses GitHub Actions runners to provide the missing execution environment; no cloud resources are provisioned or deployed.

## Update — implementation resumed without GitHub Actions (2026-12-21)

Per user direction, removed `.github/workflows/unit-tests.yml` from the feature branch. The queued Actions run is intentionally ignored; no attempt is made to use GitHub Actions as the test runner.

Implementation has started directly in the repository:
- uv workspace and Python 3.12 tooling configuration
- I1 port Protocols for LLM, embeddings, reranking, OCR, vector store, SQL store, object store, queue, cache and ACL resolver
- I3 ingestion event/state contract
- I5 Pinecone vector record identity and metadata
- I7 tenant context and RS256/JWKS JWT verifier
- I8 validated environment settings
- initial OpenAPI contracts, tenant-scoped PostgreSQL RLS schema, local Docker Compose dependencies
- in-memory adapters and unit tests for contracts, JWT verification, adapter behavior, RLS migration and doc-service upload lifecycle
- initial tenant-scoped document upload / completion API with idempotent IngestJob publication

**Still open:** this execution environment cannot check out the repository or run `uv`, pytest, Ruff or mypy. Tests are being authored, not reported as executed. The `uv.lock` still needs to be generated and committed from a working uv environment. Continue implementation and record further blockers here or in separate issue Markdown files. Do not open or merge the final PR until all required validation has real passing evidence.
