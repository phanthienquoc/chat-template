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
| 7.1 — MCP Streamable HTTP OAuth resource boundary | Implementer 1 | Core adapter implemented; runtime wiring incomplete | Unit tests authored; NOT RUN / DEFERRED | Added RFC 9728 metadata route, resource-metadata bearer challenge, JWT/scope gate and authenticated ASGI mount. A concrete configured FastMCP entrypoint/lifespan is still required. |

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
