# ISSUE-0002 — GitHub Actions workflow disable operation unavailable

- **Status:** Open — no workflow definitions found in inspected refs
- **Severity:** Integration capability / administrative verification
- **Updated:** 2026-12-22
- **Repository:** `phanthienquoc/chat-template`
- **Scope:** User request to disable GitHub Actions without deleting or weakening workflow definitions

## Evidence

- Repository metadata reports `admin: true`, `maintain: true`, and `push: true` for the connected account.
- The available GitHub connector action catalog exposes workflow-run reads and rerun operations, but no workflow-disable mutation. The GitHub REST documentation confirms the supported endpoint is `PUT /repos/{owner}/{repo}/actions/workflows/{workflow_id}/disable`, requiring repository `Actions: write`; no matching mutation is available in this connection. See https://docs.github.com/en/rest/actions/workflows#disable-a-workflow.
- Recursive Git tree inspection found no `.github/workflows/` paths on:
  - `master`
  - `feat/rag-mvp-code-first`
  - `feat/rag-pdf-parser-implementer-1`
- The generic GitHub fetch operation is GET-only. An attempt to inspect `GET /repos/phanthienquoc/chat-template/actions/workflows?per_page=100` was rejected by the connector URL allowlist (HTTP 400), so workflow state could not be read through that route.
- Earlier history records removal of `.github/workflows/unit-tests.yml`; this run did not delete, recreate, or weaken workflow definitions.

## Impact

No workflow definitions are currently present in the inspected default or implementation branches, so there is no visible workflow file to disable. The connector cannot invoke the repository-level workflow-disable setting or verify the Actions settings toggle. Do not claim that GitHub Actions were explicitly disabled.

## Attempted approaches

1. Inspected repository metadata and available permissions.
2. Inspected recursive Git trees for the default branch and both RAG implementation branches.
3. Attempted to inspect the Actions workflow collection; the fetch allowlist rejected that collection endpoint.
4. Inspected the connected GitHub action catalog; no supported workflow-disable operation is exposed.

## Next action

If an explicit repository-level Actions disablement is still required, verify GitHub Settings → Actions → General or provide an administrative integration that exposes the supported workflow-control operation. Preserve workflow definitions; do not delete or weaken YAML as a workaround.
