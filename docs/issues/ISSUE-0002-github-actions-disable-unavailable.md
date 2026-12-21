# ISSUE-0002 — GitHub Actions workflow disable operation unavailable

- **Status:** Open
- **Severity:** Permissions / integration capability
- **Detected:** 2026-12-21
- **Repository:** `phanthienquoc/chat-template`
- **Branch:** `feat/rag-mvp-code-first`
- **Scope:** User request to disable GitHub Actions without deleting or weakening workflow definitions

## Evidence

- The connected GitHub repository metadata reports repository `admin: true`, `maintain: true`, and `push: true`.
- The GitHub connector actions exposed in this execution include workflow-run reads and rerun operations, but do not expose a supported workflow-disable operation.
- Recursive Git tree inspection of both `master` (commit `b92546d4643884b53e9151985723538b648765f7`) and `feat/rag-mvp-code-first` (commit `6f156d03a3abff37586f43043b6eb622625aab02`) found no `.github/workflows/` directory or workflow YAML files.
- The Actions workflow collection endpoint is rejected by the connected fetch allowlist, so the workflow inventory cannot be enumerated through this connector. The inspected feature branch tree has no `.github/workflows/` files; master inventory still requires direct Actions settings/API verification.
- Existing `ISSUE-0001` documents that a previous run deleted `.github/workflows/unit-tests.yml`. This implementation does not delete, recreate, or weaken any workflow.

## Impact

There is currently no workflow file visible in either branch to disable. The connector cannot perform a workflow-disable operation, so Actions enabled/disabled state cannot be verified or changed through this integration. No claim is made that GitHub Actions are disabled.

## Attempted approaches

1. Inspected repository metadata and permissions.
2. Inspected recursive trees for `master` and `feat/rag-mvp-code-first`.
3. Attempted to inspect the Actions workflow collection and a known workflow endpoint.
4. Confirmed the available GitHub connector actions do not include a workflow-disable API.

## Next action

If Actions must be explicitly disabled at repository level, use GitHub repository Settings → Actions → General and restrict/disable Actions there, or grant a supported administrative workflow-control integration. Preserve any workflow YAML definitions; do not delete them as a workaround.
