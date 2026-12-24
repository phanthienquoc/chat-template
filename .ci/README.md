# Repository-wide CI / CI toàn repository

This directory is the single control plane for repository validation. Keep CI scripts, test discovery, project inventory, migration orchestration, report conventions and maintenance instructions here.

GitHub requires workflow YAML under .github/workflows/. The only file outside this directory is the thin dispatcher .github/workflows/ci.yml; it delegates every quality/test command to .ci/scripts/ci.sh and contains no duplicated project commands.

## Current project inventory

| Area | Current source | Validation |
|---|---|---|
| Shared contracts | packages/rag-contracts | Contract/unit tests, Ruff, mypy, coverage |
| Core domain | packages/rag-core | Unit/contract tests, Ruff, mypy, coverage |
| External clients | packages/rag-clients | Unit tests, Ruff, mypy, coverage |
| Document service | services/doc-service | Service-local tests when present, Ruff, mypy, coverage |
| Query API | services/query-api | Service-local tests, Ruff, mypy, coverage |
| Ingest worker | services/ingest-worker | Service-local tests, Ruff, mypy, coverage |
| MCP server | services/mcp-server | Service-local tests, Ruff, mypy, coverage |
| Evaluation runner | jobs/eval-runner | Workspace/type-check inventory; no test source discovered on the reviewed master |
| Repository tests | tests/unit, tests/contracts, tests/integration | Unit, contract and disposable-service integration |

The current repository has no .github/workflows/, no infra/ directory, no Node workspace/lockfile, and no deploy source/test tree. The legacy Makefile/root package.json reference infra/; CI deliberately does not call those stale aliases or invent an infra job. Add Node/CDK/Helm gates only when their source, lockfile and deterministic commands exist.

## Pipeline

Three independent required-check candidates run on pull requests targeting master, pushes to master, and manual dispatch:

1. **CI / quality** — Python 3.12 workspace install, Ruff, strict mypy.
2. **CI / unit-contract** — discovers test_*.py across packages/, services/, jobs/, and tests/, excluding integration directories; runs pytest-cov and writes JUnit XML plus Cobertura coverage XML.
3. **CI / postgres-redis-integration** — starts disposable PostgreSQL 16 and Redis 7 services, applies all repository SQL migrations in lexical order to that disposable database only, then runs every discovered integration test with RAG_TEST_DATABASE_URL and RAG_TEST_REDIS_URL. It also emits JUnit and Cobertura reports.

All project commands are invoked through bash .ci/scripts/ci.sh <quality|unit-contract|integration>.

## Local commands

~~~bash
bash .ci/scripts/bootstrap.sh
bash .ci/scripts/ci.sh quality
bash .ci/scripts/ci.sh unit-contract
# Requires disposable PostgreSQL 16 + Redis 7 and the environment variables below:
RAG_TEST_DATABASE_URL=postgresql://rag:rag@localhost:5432/rag
RAG_TEST_REDIS_URL=redis://localhost:6379/0
bash .ci/scripts/ci.sh integration
~~~

The integration command applies migrations to the database named by RAG_TEST_DATABASE_URL. Never point it at production, staging or any shared database.

## Dependency reproducibility

The reviewed master has no uv.lock. Until a real resolver run can generate and commit one, bootstrap uses uv sync --all-packages --all-groups and resolves the declared constraints on the runner. This is functional but not fully reproducible. Follow-up: generate/commit uv.lock in a runnable environment, then change bootstrap to uv sync --all-packages --all-groups --locked.

## Reports and coverage

JUnit XML and Cobertura XML are written to CI_REPORT_DIR (defaults to .ci/reports). GitHub Actions sets it to .ci/reports and uploads both reports even when a test job fails. Coverage is reported per current Python workspace module; no minimum threshold is enforced until the baseline has been observed and reviewed. Do not commit generated reports.

## Security and execution boundary

- Workflow permissions are read-only (contents: read).
- No production credentials, provider API keys, deployment steps, image publishing, cloud provisioning or shared database access.
- PostgreSQL migrations execute only against the ephemeral GitHub Actions PostgreSQL service.
- GitHub Actions becomes active for PR events after the workflow is merged into the default branch. This Draft PR does not authorize merging and no workflow is triggered by this implementation session.
- After merge, repository administrators may require the stable check names above in branch protection/rulesets. This PR does not modify repository settings.
- CI results are NOT RUN / DEFERRED until an actual GitHub-hosted workflow run produces evidence.
