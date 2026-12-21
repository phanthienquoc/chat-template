# RAG MVP implementation ledger

This ledger records task-level progress for the parallel implementation. The approved plan remains the source of scope and acceptance criteria. Task ownership is based on the numeric task ID in `docs/external/rag-mvp-plan.md`: Implementer 1 owns odd IDs; Implementer 2 owns even IDs.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 3.2 — PDF text-layer + OCR parser | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Parser handles text-only, scanned and mixed PDFs; validates OCR page range, duplicates and completeness; preserves document/page/section metadata. |
| 3.3 — Structure-aware PDF chunker | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Preserves table blocks and numbered sections; configurable 400–800 token target and 12.5% overlap; tokenizer injectable. |
| 4.1 — CSV schema normalization and row serialization | Implementer 2 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added duplicate schema-source detection, strict CSV parsing, required-value validation, duplicate primary-key rejection, extra-cell rejection, UTF-8 handling, finite numeric validation and edge-case tests. |
| 5.1 — Semantic vs analytical router | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added accent-insensitive Vietnamese analytical intent patterns while retaining English patterns and semantic-by-default behavior. |

## Implementer 1 — current run (2026-12-22)

- Branch: `feat/rag-pdf-parser-implementer-1`.
- Inspected current branch head, task ledger, approved plan, router, query service and existing router tests before changes.
- Task 5.1: updated `packages/rag-core/rag_core/retrieval/router.py` with Unicode diacritic normalization and Vietnamese aggregate/grouping/count/trend phrases.
- Added Vietnamese analytical and semantic cases in `tests/unit/test_query_router.py`.
- Targeted unit-test command for later validation: `uv run pytest tests/unit/test_query_router.py`.
- Related query service unit-test command: `uv run pytest tests/unit/test_query_service.py`.
- Full unit-test command for later validation: `uv run pytest`.
- Unit-test execution: **NOT RUN / DEFERRED**. No tests were executed.
- Ruff, mypy and build were not run because the connected GitHub integration exposes repository file operations but no checked-out working tree or command runner.
- GitHub Actions inspection: recursive repository trees for `master`, `feat/rag-mvp-code-first` and this branch contain no `.github/workflows/` paths. There are currently no workflow files in those refs to disable. The connected GitHub tool catalog still exposes no workflow-disable mutation; no claim is made that a workflow-disable API was called.
- No PR or merge created. Unit tests and required validation remain unverified; merge gate stays closed.
- No deployment, cloud, infrastructure or production resources were touched.
