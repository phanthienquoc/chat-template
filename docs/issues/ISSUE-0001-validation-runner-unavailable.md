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


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Vấn đề môi trường / xác thực.
- **Phạm vi:** Triển khai RAG MVP trên nhánh `feat/rag-mvp-code-first`.

### Hiện trạng
Phiên làm việc hiện tại có thể thao tác file qua GitHub nhưng không thể checkout repository hoặc chạy lệnh dự án do môi trường không phân giải được `github.com` và không có môi trường Python/Node cục bộ. Workflow `.github/workflows/unit-tests.yml` đã bị xoá theo yêu cầu; bỏ qua run Actions đang chờ và không tạo lại workflow.

### Ảnh hưởng
- Unit test đã được viết nhưng **chưa chạy**.
- Chưa tạo được `uv.lock`; Ruff, mypy, kiểm thử CDK/Helm và Docker Compose smoke test cũng chưa được thực thi.
- Không được tuyên bố kiểm thử thành công hoặc merge khi chưa có bằng chứng xác thực.

### Hướng xử lý
1. Tiếp tục triển khai độc lập và viết unit test trên nhánh feature, không chờ Actions.
2. Ghi blocker độc lập trong `docs/issues/` và tiếp tục các luồng không phụ thuộc.
3. Tạo `uv.lock` khi có môi trường uv phù hợp.
4. Chạy đầy đủ test, lint, typecheck và kiểm tra IaC khi có runner.
5. Chỉ tạo PR/merge vào `master` sau khi toàn bộ validation bắt buộc có kết quả pass thực tế.

### Ràng buộc
Không deploy, provision cloud, migrate production, thay đổi cluster hoặc release. Không sửa `platform-infra` issue #2041. Không tạo lại GitHub Actions nếu chưa có yêu cầu mới.

### Tiến độ bổ sung
Các adapter, luồng upload/ingest PDF-CSV, auth/ACL, retrieval, SQL guard và query API đã có code cùng unit test tương ứng. Các phần còn thiếu được tách thành ISSUE-0002 đến ISSUE-0008. Test vẫn chưa được chạy.
