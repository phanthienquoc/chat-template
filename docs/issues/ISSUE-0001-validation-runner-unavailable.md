# ISSUE-0001 — Local implementation and test runner unavailable

- **Status:** Open
- **Severity:** Environment / validation
- **Detected:** 2026-12-21
- **Repository:** `phanthienquoc/chat-template`
- **Branch:** `feat/rag-mvp-code-first`
- **Scope:** RAG MVP implementation

## Observation

The repository is accessible through the GitHub integration, but this execution session cannot check out the repository or run project commands. A previous `git clone` failed because the runtime could not resolve `github.com`. GitHub file operations are available, but no repository shell or local Python/Node dependency environment is attached.

Per user direction, `.github/workflows/unit-tests.yml` has been deleted from the feature branch. The queued Actions run is intentionally ignored; do not recreate or depend on GitHub Actions for this project.

## Impact

- Unit tests are being authored alongside implementation, but have **not been executed**.
- `uv.lock` has not yet been generated because `uv lock` cannot be run in this session.
- Ruff, mypy, CDK tests/synth, Helm rendering and Docker Compose smoke tests also remain unexecuted.
- Do not claim test success or merge code without real validation evidence.

## Implementation progress

- Python 3.12 uv workspace and root development tooling configuration.
- I1 port Protocols for LLM, embedding, rerank, OCR, vector store, SQL store, object store, queue, cache and ACL resolver.
- I3 ingestion event and lifecycle state contract.
- I5 Pinecone record ID and tenant/ACL/source metadata.
- I7 tenant context, RS256/JWKS JWT verifier and authoritative doc-service ACL resolver.
- I8 validated environment settings.
- OpenAPI contract drafts for doc-service and query-api.
- PostgreSQL initial schema with tenant RLS policies.
- Local Docker Compose dependencies: PostgreSQL, Redis, MinIO and ElasticMQ.
- In-memory adapters for unit tests.
- Tenant-scoped document upload/completion API with idempotent IngestJob publication.
- PDF text extraction/chunking, CSV schema validation and row serialization.
- Semantic/analytical query routing, SQL AST allowlist guard, ACL-aware retrieval and cache-key construction.
- Unit tests authored for contracts, JWT, ACL resolver, adapters, document upload, PDF/CSV processing, SQL guard, query routing, retrieval and cache keys.

## Resolution path

1. Continue implementing all remaining MVP features and their unit tests on `feat/rag-mvp-code-first`; do not wait for the ignored Actions run.
2. Record independent blockers as Markdown under `docs/issues/` and continue unrelated work.
3. Generate and commit `uv.lock` when a usable local uv environment is available.
4. Execute the full repository unit-test suite and required lint/typecheck/IaC validations when a working execution environment becomes available.
5. Create and merge the final PR into `master` only after the required full validation suite has real passing evidence.

## Guardrails

- No deployment, cloud provisioning, production migration, cluster mutation or release action.
- Do not modify `platform-infra` issue #2041; it is reference context only.
- Do not stop or pause the existing implementation schedules because of this issue.
- Do not recreate GitHub Actions workflows unless the user explicitly requests it.

## Implementation progress update (2026-12-21)

Additional code slices now present on the feature branch:
- RS256/JWKS auth dependency and authoritative ACL lookup/post-check endpoints.
- Tenant-scoped document upload, ACL update and internal ingest-context APIs.
- Presigned S3 uploads bind content type, content length and SHA-256 metadata; completion verifies size and checksum before enqueueing.
- S3, SQS, Redis, Pinecone Vector REST, PostgreSQL read-only SQL, Textract and model-provider adapters.
- PDF paragraph/table extraction, CSV schema validation/PII exclusion, ingestion processor and SQS worker.
- Query intent routing, ACL-filtered vector retrieval, mandatory doc-service post-check, grounded generation, SSE API, query response cache and guarded CSV Text-to-SQL handler.
- Corresponding unit tests were added for these code paths.

New implementation gaps have been recorded separately:
- `ISSUE-0002-doc-service-persistence.md`
- `ISSUE-0003-csv-relational-ingestion.md`
- `ISSUE-0004-mcp-server-oauth.md`
- `ISSUE-0005-infrastructure-and-deployment-code.md`

The tests remain authored but not executed. Continue independent implementation; do not wait on or recreate GitHub Actions.

## Additional implementation update

- Added Pinecone active-index filtering to retrieval and ACL-aware query response caching.
- Added S3-validated SHA-256 upload checksums and declared-size verification before SQS publication.
- Added local MinIO bucket initialization, ElasticMQ ingest/DLQ configuration and endpoint settings.
- Hardened the PostgreSQL SQL adapter to execute the AST-guarded statement inside a read-only, tenant-scoped transaction.
- Added PDF mixed text/scanned-page OCR fallback and table-boundary extraction.
- Added normalized provider/network error handling and explicit JWKS-unavailable responses.

- Added deterministic sparse lexical hashing and normalized dense/sparse hybrid Pinecone query weighting; retrieval filters by tenant, active index and ACL.
- Added explicit issues for active-index persistence and incremental provider streaming (`ISSUE-0007`, `ISSUE-0008`).


## Current operating decision — code-first without execution environment / Quyết định hiện tại — code-first khi chưa có môi trường chạy

The user confirmed on 2026-12-22 that no runnable environment is available. Continue implementation in interfaces, contracts, schemas/migration source, production code, adapters, fakes and authored test source. This issue is a validation constraint only; it must not pause either implementer or block independent code tasks.

Người dùng xác nhận ngày 22/12/2026 hiện chưa có môi trường thực thi. Tiếp tục implement interface, contract, schema/source migration, production code, adapter, fake và test source. Issue này chỉ là giới hạn validation; không được pause implementer hoặc chặn task code độc lập.

Until the user provides an environment, do not execute tests, lint, type-check, builds, Docker Compose, migrations, Helm/CDK commands, GitHub Actions/CI, deployment or cloud operations. Record all validation as **NOT RUN / DEFERRED**. No passing result may be inferred from authored test files or source inspection.

Cho tới khi người dùng cung cấp môi trường, không chạy test, lint, type-check, build, Docker Compose, migration, Helm/CDK, GitHub Actions/CI, deployment hoặc cloud operations. Ghi validation **NOT RUN / DEFERRED**. Không suy ra kết quả pass từ test source hoặc source inspection.

Both implementers must continue their owned tasks in parallel following [QA-0008](../qas/QA-0008-code-only-implementation-coordination.md). Do not pause, disable or change the recurrence of either schedule.
