# QA-0035 — Repository-wide GitHub Actions CI boundary and validation plan
# QA-0035 — Ranh giới CI GitHub Actions và kế hoạch kiểm thử toàn repository

- **Status / Trạng thái:** APPROVED — explicit user authorization received on 2026-12-24 to recreate GitHub Actions CI and run the repository test suite in GitHub-hosted runners after merge. This supersedes the historical no-recreation note only for the CI workflow defined here. / **ĐÃ PHÊ DUYỆT** — ngày 2026-12-24, người dùng yêu cầu rõ ràng tạo lại GitHub Actions CI và chạy test repository trên GitHub-hosted runner sau khi merge. Quyết định này chỉ thay thế ghi chú lịch sử không tạo lại workflow đối với CI được định nghĩa tại đây.
- **Owner / Chủ sở hữu:** Solution Architect (design and orchestration); implementation may be delegated by SA after this contract.
- **Task ID:** CI-001 — repository-wide CI foundation.
- **Severity / Mức độ:** P1 — repository quality/release reliability.
- **Reviewed default branch / Master đã rà soát:** `bf79a34670d0174386b61680a8d5e210844ea002`.
- **Evidence / Bằng chứng:** root `pyproject.toml`, `Makefile`, `package.json`, `README.md`; workspace package manifests; `tests/{unit,contracts,integration}`; `services/*/tests`; migrations `packages/rag-contracts/migrations/*.sql`; historical CI decisions in `docs/qas/QA-0008`, `docs/issues/ISSUE-0001`, and `docs/issues/2026-12-21-github-actions-disable-blocker.md`.
- **Decision options / Các phương án:** (A) scatter independent workflows/scripts across packages; (B) centralize CI orchestration/config/docs in one `.ci/` directory and keep one minimal GitHub-required entrypoint at `.github/workflows/ci.yml`; (C) leave CI disabled. **Selected: B.** The user explicitly requested CI, so option C is superseded. Option A is rejected to prevent duplicated policy.
 
## 1. Approved architecture / Kiến trúc được duyệt

1. `.ci/` is the single source of truth for CI plan, project inventory, bootstrap, quality gates, test discovery, disposable integration database migration and report conventions.
2. GitHub requires workflow definitions under `.github/workflows/`; therefore `.github/workflows/ci.yml` is a deliberately thin dispatcher only. It must not duplicate test or quality commands.
3. The workflow runs on pull requests targeting `master`, pushes to `master`, and manual `workflow_dispatch`. It uses read-only repository permissions, concurrency cancellation, bounded job timeouts and no production credentials.
4. Python workspace baseline is Python 3.12 and uv. Quality gates are Ruff and mypy using the repository's existing configured commands.
5. Unit/contract discovery must explicitly include both `tests/` and `services/`; relying on root pytest `testpaths = ["tests"]` would miss service-local tests.
6. Integration tests run separately against disposable GitHub-hosted PostgreSQL 16 and Redis 7 services. SQL migrations are applied only to that ephemeral PostgreSQL service, in sorted filename order, before integration tests. No production/staging database is reachable or configured.
7. The workflow does not deploy, provision cloud resources, publish images, access external model providers, or use production secrets.
8. Current inventory has Python workspace members under `packages/`, `services/`, and `jobs/eval-runner`. Existing test roots are `tests/` and service-local `services/*/tests`. The repository currently has no `.github/workflows/`, no `infra/` directory despite stale Makefile/package aliases, no Node lockfile/workspace, and no discovered deploy source/test suite. Do not invent Node/CDK/Helm jobs for absent components; add them only when source and deterministic commands exist.
9. `uv.lock` is absent on the reviewed master. Initial workflow must use `uv sync --all-packages --all-groups` without falsely claiming locked reproducibility. A committed `uv.lock` and frozen sync are a follow-up acceptance item once a real resolver run can be performed.

## 2. Test and quality plan / Kế hoạch test và quality gate

- **Quality job:** install workspace, run `uv run --all-packages ruff check .` and `uv run --all-packages mypy packages services jobs`.
- **Unit + contract job:** discover `test_*.py` under `tests/` and `services/`, excluding all `*/integration/*`; run pytest with JUnit XML output.
- **PostgreSQL + Redis integration job:** wait for healthy PostgreSQL 16 and Redis 7; apply every `packages/rag-contracts/migrations/*.sql` file to the disposable database with stop-on-error; discover and run every `test_*.py` under integration directories with `RAG_TEST_DATABASE_URL` and `RAG_TEST_REDIS_URL`.
- **Reports:** keep JUnit XML and optional logs under `.ci/reports/`; upload reports even on failure. Do not commit generated reports.
- **Future extension:** add package build, security/dependency audit, IaC validation or coverage thresholds only after the relevant source, deterministic toolchain and baseline are available. Do not invent passing thresholds.
 
## 3. Acceptance criteria / Tiêu chí nghiệm thu

1. All CI orchestration scripts/config/docs (except the GitHub-required thin workflow file) live under one `.ci/` directory.
2. The workflow has exactly the three stable required check names: `CI / quality`, `CI / unit-contract`, and `CI / postgres-redis-integration`.
3. Every root and service-local unit/contract test is discovered; integration tests are not silently skipped in the integration job.
4. PostgreSQL migrations run only against the disposable CI service and stop on the first SQL error.
5. Workflow permissions are least-privilege; no secrets, deployment, cloud or production steps.
6. Failure reports are uploaded and job timeouts/concurrency are configured.
7. README/CI documentation accurately states that Actions become active for PR events after this workflow is merged to the default branch. Creating this Draft PR does not authorize merging or triggering a workflow.
8. Required-check branch protection is an operator/repository-settings follow-up; this code task must not alter repository rulesets or branch protection.
9. Until the workflow is merged and a GitHub-hosted run produces evidence, all CI/test/lint/type-check results remain **NOT RUN / DEFERRED**.

## 4. Explicit non-goals / Ngoài phạm vi

- Do not run GitHub Actions, tests, builds, lint, type-check, migrations, Docker Compose or database commands in this implementation session.
- Do not change branch protection/rulesets, secrets, schedules, deployment workflows or production/cloud resources.
- Do not move or duplicate application tests into `.ci/`; existing tests remain next to their package/service or under repository `tests/`. `.ci/` owns discovery and orchestration only.
- Do not treat historical issue text as a current prohibition: the explicit user request on 2026-12-24 authorizes the new CI workflow only. Historical notes remain preserved.

## 5. Handoff / Bàn giao

SA implements the central `.ci/` harness and the thin workflow on a dedicated feature branch from the reviewed master. Open a Draft PR with exact paths, commands and deferred validation. After explicit merge authorization and merge, GitHub Actions may execute on subsequent PR/push events. Repository administrators must then mark the three stable job names as required checks if desired.
