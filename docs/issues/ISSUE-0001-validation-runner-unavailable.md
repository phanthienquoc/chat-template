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
