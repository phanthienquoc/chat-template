# QA-0015 — F2.1 reconciliation decision after Implementer 1 escalation
# QA-0015 — Quyết định đồng bộ F2.1 sau escalation của Implementer 1

- Date / Ngày: 2026-12-22
- Status / Trạng thái: Decision made; source reapplication authorized with explicit file map / Đã quyết định; cho phép áp dụng lại source theo file map cụ thể
- Related: F2.1, F2.3, ISSUE-0002, QA-0014, PR #33

## Decision / Quyết định

Choose option A from QA-0014, but do not perform a blind whole-branch merge. Reapply the reviewed PR #33 implementation onto a fresh branch from the latest master using the file map below. The current source snapshots were compared directly. No master-only behavior was found in the four overlapping service files; the PR versions contain the required durable repository behavior and, in app.py, the principal-groups route.

Chọn phương án A trong QA-0014, nhưng không merge mù toàn bộ branch. Áp dụng lại implementation đã review từ PR #33 lên branch mới tạo từ master mới nhất theo file map bên dưới. Đã đối chiếu trực tiếp source hiện tại. Không phát hiện behavior chỉ có trên master trong bốn service files bị overlap; phiên bản PR chứa durable repository behavior cần thiết và route principal-groups trong app.py.

## Exact file map / File map chính xác

| Path | Master state | PR #33 state | Required action |
|---|---|---|---|
| `services/doc-service/pyproject.toml` | No psycopg dependency | Adds `psycopg[binary]>=3.2,<4` | Keep PR dependency addition |
| `services/doc-service/rag_doc_service/app.py` | Sync service calls; no principal-groups route | Async durable calls, ACL revision response, principal-groups route | Use PR implementation; preserve all existing routes and add no guessed endpoint |
| `services/doc-service/rag_doc_service/main.py` | Constructs in-memory DocumentService | Requires DATABASE_URL and injects PostgresDocumentRepository | Use PR implementation; preserve OAuth/S3/SQS settings and fail-fast behavior |
| `services/doc-service/rag_doc_service/service.py` | In-memory dictionaries and direct queue publish | Repository-backed async service and event-type-scoped outbox publisher | Replace in-memory production implementation with PR durable implementation; retain in-memory only as a test fake if needed |
| `packages/rag-contracts/rag_contracts/ports/document_repository.py` | Absent | Adds shared port and DTOs | Add from PR #33 |
| `packages/rag-contracts/migrations/003_document_repository_outbox.sql` | Absent | Adds repository/outbox schema and RLS | Add from PR #33 as source only; do not execute |
| `services/doc-service/rag_doc_service/postgres_repository.py` | Absent | Adds PostgreSQL adapter | Add from PR #33 |
| `tests/integration/test_document_repository_postgres.py` | Absent | Adds repository integration coverage | Add from PR #33 |
| `tests/unit/test_document_service_repository.py` | Absent | Adds service coverage | Add from PR #33 |

## Required reapplication procedure / Quy trình áp dụng lại

1. Re-read latest master HEAD immediately before creating/rebasing the implementation branch.
2. Create a new I1-owned branch from that exact master SHA.
3. Apply only the nine paths listed above. Do not copy PR #33's stale task-ledger or QA-0011 snapshot; retain latest master docs.
4. For app.py/main.py/service.py, compare resulting files against both current master and PR #33; retain all PR behavior described above. If a new master-only hunk appears after this decision, stop and report that exact hunk rather than overwrite it.
5. Keep Implementer 2 paths untouched. Keep PR draft. Never force-push or update the old PR #33 branch by non-fast-forward.
6. Update ISSUE-0002 and task ledger on the fresh branch only if necessary, using latest master versions; SA owns master documentation.

## Acceptance / Nghiệm thu

- Shared port and migration 003 are present as source.
- PostgreSQL adapter implements the complete port, including deletion and event-type-scoped outbox methods.
- Production build_app injects PostgresDocumentRepository; production DocumentService has no in-memory persistence.
- All tenant transactions set transaction-local tenant context and use correct write role.
- Upload/job/outbox, ACL revision/outbox and deletion/CSV progress preserve stated transaction boundaries.
- Authenticated app routes use async repository-backed methods; principal-groups internal route remains available.
- Tests are authored but not executed. F2.1/F2.3 remain IN PROGRESS until source review and later runtime acceptance.

## Validation / Kiểm chứng

Tests, migrations, lint, type-check, build, CI, deployment and cloud operations remain **NOT RUN / DEFERRED**. This decision authorizes source reapplication only.
