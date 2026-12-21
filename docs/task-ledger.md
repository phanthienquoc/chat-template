# RAG MVP implementation ledger

This ledger records task-level progress for the parallel implementation. The approved plan remains the source of scope and acceptance criteria. Task ownership is based on the numeric task ID in `docs/external/rag-mvp-plan.md`: Implementer 1 owns odd IDs; Implementer 2 owns even IDs.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 3.2 — PDF text-layer + OCR parser | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Parser handles text-only, scanned and mixed PDFs; validates OCR page range, duplicates and completeness; preserves document/page/section metadata. |
| 3.3 — Structure-aware PDF chunker | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Preserves table blocks and numbered sections; configurable 400–800 token target and 12.5% overlap; tokenizer injectable. |
| 4.1 — CSV schema normalization and row serialization | Implementer 2 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added duplicate schema-source detection, strict CSV parsing, required-value validation, duplicate primary-key rejection, extra-cell rejection, UTF-8 handling, finite numeric validation and edge-case tests. |

## Current run

- Branch: `feat/rag-mvp-code-first`
- Implementer: 2 (even task IDs only)
- Changes: `packages/rag-core/rag_core/chunking/csv.py`, `tests/unit/test_csv_serializer.py`
- Unit-test command to run later: `uv run pytest tests/unit/test_csv_serializer.py`
- Full unit-test command to run later: `uv run pytest`
- Unit-test execution: **NOT RUN / DEFERRED**, as explicitly requested.
- No static/type/lint/build validation was executed in this session because the connected GitHub interface provides repository file operations but no checked-out working tree or command runner.
- No merge or deployment performed. Merge remains gated on full unit tests and required validation evidence.
- The repository did not contain a separate task-ledger file before this run; this file now records only work directly verified in this run. Other task statuses remain unclaimed until inspected and recorded.


## Implementer 1 — current run (2026-12-21)

- Branch: `feat/rag-pdf-parser-implementer-1`.
- Tasks: 3.2 parser/OCR and 3.3 structure-aware PDF chunking. Task 3.2 code and parser tests were already present on branch and were inspected; task 3.3 was hardened to keep oversized numbered sections atomic rather than splitting them into word fragments.
- Added unit cases for oversized numbered-section preservation and table boundary/overlap behavior.
- Unit-test execution: **NOT RUN / DEFERRED** by instruction.
- Exact unit-test commands for later validation: `uv run pytest services/ingest-worker/tests/test_pdf_parser.py` and `uv run pytest tests/unit/test_pdf_chunker.py`; full suite: `uv run pytest`.
- No lint, type-check or build command was executed; the connected GitHub integration has no checked-out worktree or command runner.
- GitHub Actions: connector metadata advertises `workflows: write`, but the available action catalog has no disable mutation and the generic fetch endpoint is GET-only. No workflow file was changed; enabled/disabled state remains unverified.
- No PR or merge created; unit tests remain deferred.
