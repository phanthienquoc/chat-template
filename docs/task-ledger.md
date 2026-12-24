# RAG MVP implementation ledger

This ledger records task-level progress for the parallel implementation. The approved plan remains the source of scope and acceptance criteria. **There is no odd/even task ownership rule.** The Solution Architect assigns any task to either implementer based on workload, dependencies, expertise, risk, capacity and non-overlapping file ownership. Historical task rows below are snapshots, not permanent ownership constraints. / **Không có quy tắc sở hữu task lẻ/chẵn.** SA phân công bất kỳ task nào cho I1 hoặc I2 dựa trên workload, dependency, năng lực, rủi ro, capacity và ranh giới file không chồng lấn. Các dòng lịch sử bên dưới chỉ là snapshot, không phải ràng buộc phân công lâu dài.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 1.1 — JWT/JWKS middleware and TenantContext | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | RS256/JWKS validation, scope checks and authoritative TenantContext; validation remains deferred. |
| 1.3 — Internal Client Credentials | Implementer 1 | Provider-neutral provider and F7.3 identity assertion integrated on draft PR #44; refresh required | Tests authored; NOT RUN / DEFERRED | PR #44 integrates PR #35 auth and PR #43 observability source, but is 57 ahead / 7 behind current master `d71aa0f`; stale docs are included. Reapply only owned auth/observability source paths on a fresh master branch. Task 0.3 remains issuer-specific operator verification only. See ISSUE-0004 and QA-0017. |
| 2.1 — Durable document/version/ACL/job repository | Implementer 1 | Fresh-master adapter and production wiring on draft PR #42; IN PROGRESS | NOT RUN / DEFERRED | PR #42 is 26 ahead / 0 behind master `d71aa0f` at the 16:05 review. It reports all 27 port methods implemented and adds rollback, FORCE RLS, production wiring, deletion state-drift and replay-authorization test source. SA source review remains pending; no runtime acceptance. PR #39 is superseded as integration candidate. See ISSUE-0002 and QA-0017. |
| 2.2 — Transactional ACL mutation and vector metadata sync | Implementer 2 | ACL processor, Pinecone updater and event-scoped consumer source on Draft PR #62; tenant source decision now resolved by QA-0026 | NOT RUN / DEFERRED | I2 owns ACL worker/Pinecone/tests and config-backed TenantIdSource wiring. I1 owns only the shared Settings field on #55. Use tenant allowlist ACL_SYNC_TENANT_IDS from deployment config; empty/invalid fails closed; process-start snapshot, tenant changes require rollout/restart. Preserve lease/fencing/revision checks and authoritative retrieval post-check. See QA-0006/0011/0026 and ISSUE-0016. |
| 2.3 — Durable document lifecycle/status and ingest job persistence | Implementer 1 | Included in fresh-master PR #42 | NOT RUN / DEFERRED | Durable DocumentService, production `build_app()` injection and source tests are included. Review transaction/RLS/idempotency and deletion lifecycle before source acceptance; runtime checks remain deferred. See ISSUE-0002 and QA-0017. |
| 2.4 — Document deletion cascade (Pinecone manifest, Postgres, S3) | Implementer 2 | Coordinator source reference PR #23; fresh-master reapplication pending | Unit tests authored; NOT RUN / DEFERRED | Consume the shared DocumentRepository from PR #42; remove private DeletionRepository; depend on durable F3.4 manifest. Use exact manifest IDs, transactional progress and retry-safe object cleanup. See ISSUE-0011 and QA-0017. |
| 3.2 — PDF text-layer + OCR parser | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Text-layer extraction, OCR fallback for scanned pages, mixed-PDF handling and page metadata. |
| 3.3 — Structure-aware PDF chunker | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Preserves table blocks and numbered sections; configurable 400–800 token target and 12.5% overlap. |
| 3.4 — Durable deterministic chunk manifest | Implementer 2 | Worker consumes QA-0025 APIs on Draft PR #61, stacked on shared storage PR #55 | Unit/contract tests authored; NOT RUN / DEFERRED | Current #61 head e53bea999bc2b172f16f671848df955f7cca43c3, based on earlier #55 handoff 04d13c44a33e326ca9fc1010d1da084999626465; #55 has since advanced to 76eb619f8325fba962e180e522d1e4282d3f9011. Refresh #61 onto current #55 without overwriting worker-only paths, then keep #62 based on refreshed #61. Preserve exact manifest completion/cleanup/ACK ordering and old-index retention. See QA-0025. |
| 5.1 — Semantic vs analytical router | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Accent-insensitive Vietnamese analytical intent patterns plus English patterns; semantic default. |
| 5.3 — Grounded generation and citations | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Evidence wrapped as untrusted data; citation output and optional reranking after ACL post-check. |
| 5.4 — SSE /v1/query and tenant-aware cache key | Implementer 2 | Fresh-master streaming/cache source on Draft PR #59 | Unit/contract tests authored; NOT RUN / DEFERRED | Current head 4379610fc6733dd5857515c5a6ede702266b28fb; 17 F5.4 source/test paths reapplied from master with no stale docs. Continue independently of F3.4/F2.2; preserve generate() compatibility, terminal SSE semantics, cancellation, lazy quota and tenant/principal/ACL/index cache identity. See QA-0010 and PR #59. |
| 7.1 — MCP Streamable HTTP OAuth resource boundary | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | FastMCP Streamable HTTP host, JWT/JWKS validation, RFC 9728 metadata and session-manager lifespan. |
| 7.2 — MCP tools, resources and prompts | Implementer 2 | Capability surface registered; concrete backend remains unimplemented | Unit/contract tests authored; NOT RUN / DEFERRED | Implement concrete backend for four tools, three resource templates and two prompts using I1's existing downstream-auth port. Use typed bounded DTOs, verified tenant context only and per-resource ACL checks. Current MCP entrypoint still registers UnavailableMcpBackend. See QA-0013/0017. |
| 7.3 — Downstream server credentials | Implementer 1 | Auth source integrated in draft PR #44; capability backend remains unavailable | NOT RUN / DEFERRED | Dual service bearer + RS256 identity assertion source exists, but MCP still registers `UnavailableMcpBackend`. F7.2 I2 must implement the concrete backend against approved typed contracts; do not claim F7.3 end-to-end complete. See ISSUE-0004 and QA-0017. |
| 9.1 — CDK network/EKS foundations | Implementer 1 | Network foundation source on draft PR #41; EKS remains gated | NOT RUN / DEFERRED | PR #41 is 12 ahead / 0 behind master `d71aa0f`; includes CDK app and VPC/network stack source only. Do not add EKS constructs until task 0.5 compatibility decision. No CDK validation or cloud operation. See ISSUE-0005 and QA-0017. |
| 8.2 — Anthropic API + Pinecone Inference embedding/rerank preset | Implementer 2 | Adapter hardening and regression coverage expanded | Unit tests authored; NOT RUN / DEFERRED | Factory and provider adapters exist; added sparse vector consistency, finite embedding values, rerank index/score validation, duplicate detection and 429 mapping tests. |
| 9.3 — Helm chart for services, Redis and eval CronJob | Implementer 1 | Partial implementation; acceptance pending | Helm lint/template NOT RUN; unit tests NOT RUN / DEFERRED | Chart/templates and staging values added; eval runner image/entrypoint and render validation remain outstanding. |
| 10.2 — Cross-tenant leak, ACL revoke, cache isolation and SQL AST bypass | Implementer 2 | Security regression coverage expanded | Unit/integration tests authored; NOT RUN / DEFERRED | Added immediate document-access revocation, same-tenant principal cache isolation, dataset allowlist isolation, and SQL AST bypass cases. Existing tenant RLS and retriever post-check tests remain in place. |
| 11.1 — OTel trace context and audit log | Implementer 1 | SDK/exporter and broad audit source on draft PR #43; integrated auth/audit candidate PR #44 | Tests authored; NOT RUN / DEFERRED | PR #43 is 15 ahead / 0 behind master `d71aa0f`; PR #44 combines auth and observability but is 57 ahead / 7 behind. Preserve MCP auth + audit wrapper; Botocore stays disabled pending privacy review; deletion audit depends on F2.1. See ISSUE-0010 and QA-0017. |
| 11.2 — Tenant RPM/TPM and monthly OCR page quotas | Implementer 2 | Implementation wired; acceptance pending | Unit/contract/integration tests authored; NOT RUN / DEFERRED | Atomic Redis fixed-window RPM/estimated-TPM counters and idempotent monthly OCR page reservations; configurable defaults 60 RPM, 60,000 estimated TPM and 5,000 OCR pages/month per tenant. |
| 4.1 — CSV schema normalization and row serialization | Implementer 2 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Added duplicate schema-source detection, strict CSV parsing, required-value validation, duplicate primary-key rejection, extra-cell rejection, UTF-8 handling, finite numeric validation and edge-case tests. |


| 4.2 — CSV row serialization, embedding and vector upsert | Implementer 2 | Already implemented in worker | Existing unit coverage authored; NOT RUN / DEFERRED | `RagIngestProcessor.process` serializes CSV rows, embeds in batches, adds sparse vectors and upserts tenant-namespaced records; `tests/unit/test_ingest_processor.py` contains CSV ingestion coverage. Verified by source inspection; no new implementation claimed. |
| 4.3 — PostgreSQL CSV dataset loading, masking and RLS | Implementer 2 | Implementation added; acceptance pending | Unit/contract tests authored; NOT RUN / DEFERRED; PostgreSQL integration pending | Transactional loader, generated table/view/policy identifiers, tenant+dataset RLS, typed columns, PII-masking view and registry upsert. See [ISSUE-0009](issues/ISSUE-0009-csv-relational-loader.md). |
| 6.3 — CSV SQL execution with read-only role, tenant RLS and statement timeout | Implementer 2 | Implementation wired; acceptance pending | Unit/integration tests authored; NOT RUN / DEFERRED | Query API resolves tenant-accessible dataset views from the RLS-protected registry, then executes only allowlisted views via `rag_readonly` with transaction-local tenant and timeout settings. |

## Current run

- Branch: `feat/rag-mvp-code-first`
- Implementer: 2 (even task IDs only)
- Changes: `packages/rag-core/rag_core/chunking/csv.py`, `tests/unit/test_csv_serializer.py`
- Unit-test command to run later: `uv run pytest tests/unit/test_csv_serializer.py`
- Full unit-test command to run later: `uv run pytest`
- Unit-test execution: **NOT RUN / DEFERRED**, as explicitly requested.
- No static/type/lint/build validation was executed in this session because the connected GitHub interface provides repository file operations but no checked-out working tree or command runner.
- Latest inspected feature-branch head before this run: `9e751bfb67a69e2958dc694d08fa7386903fe71f` (commit list and recursive tree inspected before edits).
- Current run: confirmed F4.2 is already wired in `RagIngestProcessor` and covered by `tests/unit/test_ingest_processor.py`; recorded F4.3 as blocked in `docs/issues/ISSUE-0009-csv-relational-loader.md` because only a read-only SQL adapter exists and no safe write-side dataset loader/repository is present.
- GitHub Actions: recursive feature-branch tree contains no `.github/workflows` directory. The connected GitHub fetch interface rejects Actions workflow/permissions endpoints, and the available GitHub connector actions expose no workflow-disable operation. Existing blocker `docs/issues/ISSUE-0002-github-actions-disable-unavailable.md` remains applicable; Actions are **not claimed disabled**.
- No source code was changed in this run; only task/issue Markdown records were updated. No unit tests, static checks, builds or deployments were run.
- No merge or deployment performed. Merge remains gated on full unit tests and required validation evidence.
- The repository did not contain a separate task-ledger file before this run; this file now records only work directly verified in this run. Other task statuses remain unclaimed until inspected and recorded.


## Run review — 2026-12-22

- Inspected branch history before any proposed changes. Current feature-branch HEAD is `0ff9575e31f9fa1ae9c0624876e41af18a08dc5c`; recent commits are ledger/issue documentation commits, not new F4.3 implementation. The earlier ledger note naming `9e751bfb67a69e2958dc694d08fa7386903fe71f` as the latest inspected head is stale and is superseded by this verified HEAD.
- Re-read the approved F4.3 task definition: tenant/dataset PostgreSQL loading, PII-masking view, and RLS; F4.3 depends on F4.1 and can run alongside F4.2. Re-read the current CSV schema, ingestion processor, worker package manifest, migration, and read-only SQL adapter.
- Confirmed the current worker package has no direct PostgreSQL driver dependency or CSV relational loader. The existing SQL adapter is explicitly read-only. Migration has a tenant-RLS-protected `csv_datasets` registry but no transactional loader/table/view creation path. F4.3 remains incomplete; no unsafe dynamic SQL shortcut was introduced.
- The feature-branch root listing contains no `.github` entry. GitHub Actions workflow listing was rejected by the connected fetch interface (HTTP 400, endpoint not allowed); no available GitHub connector action exposes workflow disable. Actions are not claimed disabled.
- No source files changed in this run. No unit tests, static checks, type checks, lint, builds, or deployments were run. Unit tests remain **NOT RUN / DEFERRED**.
- Next action: implement the dedicated write-side CSV dataset loader in the F4-owned ingest-worker boundary after confirming the approved architecture's exact SQL type, masked-view, grant, and table naming rules; add F4.3-specific unit/contract coverage without executing it. Keep F4.3 unchecked until acceptance evidence exists.


## Implementer 1 — integration onto latest master (2026-12-22)

- Refreshed from current `master` commit `618fed19f0f1c9b39c01eb7cf634bd7bf873ce43` after the original feature branch was found 12 commits behind and diverged.
- The original PR #4 reported `mergeable: false`; created `feat/rag-mvp-implementer-1-latest` from latest master and reapplied only Implementer 1-owned paths.
- Preserved latest master `README.md`, `Makefile`, `package.json`, Implementer 2 code, and task 4.1–4.3 records. Added Implementer 1 task status rows without replacing the newer master ledger.
- Renumbered the OTel coverage issue to ISSUE-0010 because master already uses ISSUE-0007 for the active-index pointer.
- Unit tests remain **NOT RUN / DEFERRED**; no pass is claimed. No deployment, cloud, production or cluster changes.


## Implementer 2 — F4.3 continuation (2026-12-22)

- Re-inspected current `master` and recent commits before applying changes. Master advanced to `57b171d6f7ef9e745e031c6020cc08454df183d7` with Implementer 1 odd-task work; no overlapping source paths were changed by those commits.
- Applied Implementer 2 changes on a feature branch based on the post-Implementer-1 master tree; preserved the newer Implementer 1 task ledger rows and all their code.
- Added `CsvDatasetLoader` with validated typed CSV values, generated SQL identifiers, bound row values, transactional table/view/registry replacement, transaction advisory lock, tenant+dataset RLS, PII-masking view, and SELECT-only grant on the view.
- Added additive migration `002_csv_dataset_loader_security.sql` to grant required schema privileges and demote the local Compose `rag` login from superuser so FORCE RLS is effective.
- Wired the loader into CSV ingestion in the worker entrypoint; PDF ingestion and the read-only SQL adapter remain unchanged.
- Added unit, contract, and optional disposable-PostgreSQL integration tests for typed values, identifier injection, duplicate keys, tenant isolation, PII masking, rollback, and base-table privilege denial.
- Unit tests remain **NOT RUN / DEFERRED**. Static checks, type checks, lint, builds and PostgreSQL integration tests also remain **NOT RUN** because this session has no checked-out working tree or command runner.
- No workflow files or GitHub Actions settings were changed; Actions are not claimed disabled. No cloud, production, cluster, migration execution or deployment action was performed.
- F4.3 remains acceptance-pending until validation is run in a suitable environment.


## Implementer 2 — F4.3 unblock follow-up / Tiếp tục gỡ block F4.3 — 2026-12-22

- Re-read the even-task branch against current master. The branch is based on current master and contains three Implementer 2 commits; no Implementer 1 source paths are included in this branch delta.
- Reviewed the CSV loader, worker wiring, migration and tests. Fixed test fixture newline escaping so CSV rows are separated by actual newline characters at runtime.
- Declared `psycopg[binary]` as a direct ingest-worker dependency because `csv_dataset.py` imports `psycopg` directly.
- Updated ISSUE-0009 bilingually (Vietnamese + English), preserving the rule that implementation does not imply validation passed.
- Unit tests, lint, type checks, builds and PostgreSQL integration tests remain **NOT RUN**. F4.3 is implementation-added / acceptance-pending, not complete.
- No GitHub Actions configuration, production/cloud resources, database migrations, or deployment targets were changed or executed.

- Đã kiểm tra nhánh task chẵn so với master hiện tại. Nhánh dựa trên master mới nhất và có ba commit của Implementer 2; phần thay đổi không chứa đường dẫn source do Implementer 1 sở hữu.
- Đã rà soát CSV loader, wiring của worker, migration và tests. Sửa fixture để newline trong test tạo dòng CSV thực tế khi chạy.
- Khai báo trực tiếp `psycopg[binary]` trong dependency của ingest-worker vì `csv_dataset.py` import trực tiếp `psycopg`.
- Cập nhật ISSUE-0009 song ngữ Việt–Anh; không diễn giải việc có implementation thành validation đã pass.
- Unit tests, lint, type checks, builds và PostgreSQL integration tests vẫn **NOT RUN**. F4.3 ở trạng thái đã bổ sung implementation / chờ acceptance, chưa complete.
- Không thay đổi GitHub Actions, tài nguyên production/cloud; không chạy migration trên database thật hay deploy.


## Implementer 2 — F6.3 continuation (2026-12-22)

- Inspected current `master`, the approved F6 CSV SQL task definition, query orchestration, SQL guard, PostgreSQL read-only adapter, CSV registry migration, doc-service ACL resolver and existing analytics tests.
- Wired the existing CSV analytics handler into the query API; it now has a PostgreSQL-backed dataset resolver and the existing `PostgresSqlStore`.
- Dataset discovery reads only the current tenant's registry rows under `rag_readonly`, transaction-local tenant RLS and statement timeout, then filters rows using owner, explicit-user, group and org-public ACL rules from the cached doc-service group snapshot.
- Only generated dataset views and non-PII allowed columns are exposed to Text-to-SQL. Actual SQL execution still goes through sqlglot AST guard, non-empty dataset/table allowlists, read-only transaction, `SET LOCAL ROLE rag_readonly`, `app.tenant_id`, `app.allowed_datasets` and statement timeout.
- Added unit and optional PostgreSQL integration coverage for ACL visibility and unsafe registry identifiers. Tests are **NOT RUN / DEFERRED**; static/type/lint/build checks were not run because this session has no checked-out working tree or command runner.
- No other repository or odd-numbered task paths were changed. No workflow, deployment, cloud, production or cluster operations were performed.
- F6.3 acceptance remains pending validation in a disposable PostgreSQL environment.


## Implementer 2 — F10.2 security regression coverage / Kiểm thử hồi quy bảo mật F10.2 (2026-12-22)

- Rechecked the latest master after the previous PR became unmergeable: master advanced with F6.3 analytics wiring and registry ACL filtering. Reapplied only the F10.2 test additions onto the new master, preserving those changes.
- Expanded security tests for immediate authoritative ACL revocation, cache isolation between two principals in the same tenant, per-dataset view allowlist isolation, and SQL AST bypass attempts (dangerous functions, lateral table functions, mutating CTEs, `LIMIT ALL`, and multiple statements).
- Existing retriever tests cover cross-tenant vector isolation and authoritative ACL post-check; PostgreSQL integration tests cover tenant RLS, PII masking, rollback, base-table privilege denial and dataset allowlist isolation.
- Tests are authored but **NOT RUN / DEFERRED**. No claim of security acceptance or test pass is made. No migrations, Actions, cloud resources, production systems or deployments were changed.

- Đã kiểm tra master mới sau khi PR trước không còn merge được: master đã có F6.3 analytics wiring và lọc ACL trên registry. Đã apply lại riêng các test F10.2 trên master mới, giữ nguyên các thay đổi đó.
- Mở rộng security tests cho ACL revoke có hiệu lực ngay, cache isolation giữa hai user cùng tenant, giới hạn dataset trên view và các trường hợp thử bypass SQL AST (hàm nguy hiểm, table function lateral, CTE có lệnh ghi, `LIMIT ALL`, nhiều statement).
- Test retriever hiện có bao phủ cô lập vector cross-tenant và ACL post-check; PostgreSQL integration tests bao phủ tenant RLS, masking PII, rollback, chặn đọc base table và dataset allowlist.
- Tests đã được viết nhưng **NOT RUN / DEFERRED**. Chưa kết luận security acceptance hay test pass. Không chạy migration, không sửa Actions/cloud/production và không deploy.


## Implementer 2 — F8.2 Pinecone Inference hardening / Cứng hoá Pinecone Inference F8.2 (2026-12-22)

- Rechecked the current provider factory and F8.2 adapters. Anthropic Messages and Pinecone Inference embedding/reranking adapters were already implemented; avoided duplicating them.
- Hardened Pinecone embedding response validation for finite dense values and matching sparse index/value lengths.
- Hardened rerank response parsing for valid document indices, finite scores, duplicate indices and requested top_n bounds; preserved support for both `score` and `relevance_score`.
- Added tests for rerank result mapping, out-of-range/duplicate indices, empty batches and HTTP 429 normalization.
- Tests are authored but **NOT RUN / DEFERRED**. No provider API calls or external account changes were made.

- Đã kiểm tra provider factory và adapter F8.2 hiện tại. Anthropic Messages và Pinecone Inference embedding/reranking đã có implementation; không tạo trùng.
- Cứng hoá validation embedding response: dense vector phải hữu hạn, sparse indices/values phải cùng số lượng.
- Cứng hoá rerank response: kiểm tra index thuộc batch, score hữu hạn, không trùng index và không vượt top_n; vẫn hỗ trợ cả `score` và `relevance_score`.
- Bổ sung tests cho mapping rerank, index sai phạm vi/trùng lặp, batch rỗng và HTTP 429.
- Tests đã được viết nhưng **NOT RUN / DEFERRED**. Không gọi provider API và không thay đổi tài khoản bên ngoài.


## Implementer 2 — F7.2 continuation (2026-12-22)

- Re-inspected current `master` and recent commits before applying changes. Master advanced with Implementer 1 work and other even-task merges (F10.2 and F8.2); preserved all current master source and ledger changes.
- Registered four tools (`search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`), three resource templates (document metadata, PDF page, CSV schema) and two prompts (grounded citations, PDF-vs-CSV reconciliation).
- All data tools/resources obtain tenant identity only from the verified `TenantContext` attached by the bearer middleware; caller-supplied tenant IDs are not accepted.
- Added output bounding with `max_chars`, input bounds for `top_k`, filters, document IDs and page numbers, and fail-closed behavior when verified tenant context is missing.
- Registered an explicit unavailable backend in the host. Actual downstream calls remain disabled until Implementer 1 completes F7.3 server credentials, which is already blocked on F1.3 / ISSUE-0004; no static API key or user-token passthrough was introduced.
- Added tests for registration counts, tenant propagation, citations, output bounds, resource handlers, prompt content and fail-closed backend behavior. Tests are **NOT RUN / DEFERRED**; no static/type/lint/build checks were run because no checked-out working tree or command runner is available.
- No odd-numbered task files, workflow files, production/cloud resources or other repositories were changed.
- F7.2 capability registration is implemented; end-to-end execution remains pending F7.3.


## Implementer 2 — F2.4 dependency review / Rà soát dependency F2.4 (2026-12-22)

- Reviewed the approved deletion contract, current DocumentService, ingest worker, object/vector store ports and PostgreSQL migration. Confirmed the document repository is still in-memory and chunk IDs are not persisted to `chunk_manifest`.
- Recorded F2.4 as blocked in ISSUE-0011 rather than implementing an unsafe partial delete. A safe cascade requires durable manifest state, idempotent progress and retry across Pinecone, Postgres and S3.
- Continued independent work in F8.2 and F10.2; both have been merged to master. No production or cloud delete operation was performed.
- F2.4 remains blocked; no unit tests or destructive integration tests were run.

- Đã rà soát hợp đồng deletion, DocumentService, ingest worker, object/vector store ports và PostgreSQL migration. Xác nhận document repository vẫn ở memory và chunk ID chưa được lưu vào `chunk_manifest`.
- Ghi nhận F2.4 bị chặn trong ISSUE-0011 thay vì làm một phần delete không an toàn. Cascade đúng cần manifest bền vững, tiến độ idempotent và retry giữa Pinecone, Postgres, S3.
- Tiếp tục các task độc lập F8.2 và F10.2; cả hai đã merge vào master. Không thực hiện thao tác delete trên production/cloud.
- F2.4 vẫn blocked; không chạy unit tests hoặc destructive integration tests.


## Implementer 2 — F11.2 continuation (2026-12-22)

- Re-inspected current `master`, the approved F11.2 quota task, Redis adapter, query API, ingest worker and OCR provider boundary before implementation.
- Added atomic Redis Lua counters for per-tenant fixed-window RPM and estimated TPM, plus calendar-month OCR page reservations with idempotency keys and rollback on Textract failure.
- Query API wraps the authenticated query service and LLM provider: one RPM unit is charged per query (including cache hits), and estimated input tokens plus max output tokens are reserved before each LLM call. Exceeding quota returns HTTP 429 with `Retry-After`.
- OCR quota is enforced by a wrapper around the existing ingest processor/OCR port; PDF page count is read before Textract, reservations are idempotent across job retries, and failed OCR releases a new reservation. Existing odd-task PDF parser/processor files were not edited.
- Added configurable settings and `.env.example` defaults: 60 requests/minute, 60,000 estimated tokens/minute, and 5,000 OCR pages per tenant per calendar month (UTC).
- Added unit, contract and optional Redis integration tests for tenant isolation, atomic counters, idempotency, rollback, pre-provider rejection and 429 behavior. Tests are **NOT RUN / DEFERRED**; static/type/lint/build checks were not run because this session has no checked-out working tree or command runner.
- No odd-numbered task files, workflow files, production/cloud resources or other repositories were changed.
- F11.2 implementation is wired; acceptance remains pending validation against a disposable Redis instance and the full unit suite.


## Solution Architect review — 2026-12-22 / Rà soát Solution Architect — 2026-12-22

Source of truth for this review: current master HEAD be206ad12fc3c0f5b30bc2125bd9866d117ec9b0 and recursive tree; no unit tests, CI, lint, type checks, builds, IaC rendering, deployment or cloud operations were run.

Nguồn chuẩn của lần rà soát: master HEAD be206ad12fc3c0f5b30bc2125bd9866d117ec9b0 và recursive tree; không chạy unit tests, CI, lint, type checks, build, IaC rendering, deployment hoặc thao tác cloud.

### Verified status and ownership / Trạng thái và phân công đã xác minh

| Task / Nhóm | Owner | Verified status / Trạng thái xác minh | Handoff / Bàn giao |
|---|---|---|---|
| F2.1 + F2.3 durable doc repository/API | Implementer 1 (odd) | Blocked/incomplete; DocumentService still stores documents, ACL, jobs and statuses in memory | Implement repository port + PostgreSQL adapter, transaction-local tenant RLS and job outbox per ADR-0001 §§2–3 |
| F2.2 ACL persistence + vector metadata sync | Implementer 2 (even) | Incomplete; current ACL mutation remains in-memory and there is no durable metadata-sync outbox | Implement against F2.1 repository port; persist acl_version + outbox atomically; keep access post-check |
| F2.4 deletion cascade | Implementer 2 (even) | Blocked for end-to-end acceptance by F2.1 and F3.4 prerequisites | Coordinator/state machine may proceed against shared interfaces/stubs; never S3-only delete; see ISSUE-0011 and ADR-0001 §4 |
| F3.4 chunk manifest persistence | Implementer 2 (even) | Blocked/incomplete; processor returns chunk IDs but worker does not persist them to chunk_manifest | Persist deterministic IDs after vector upsert and before INDEXED; retry idempotently |
| F1.3 + F7.3 OAuth Client Credentials | Implementer 1 (odd) | Incomplete; no server-owned token provider; current MCP host uses unavailable backend | Implement generic token provider now; split MCP_RESOURCE_URL from QUERY_API_RESOURCE_URL; Cognito RFC 8707 remains external spike 0.3 |
| F4.3 + F6.3 CSV relational path | Implementer 2 (even) | Implementation present on master; acceptance pending | ISSUE-0003 corrected as stale; ISSUE-0009 retains validation gate |
| F7.1 + F7.2 MCP host/capabilities | Implementer 1 (F7.1) / Implementer 2 (F7.2) | Runtime/auth and capability registration present; downstream integration waits on F1.3/F7.3 | Do not duplicate registered tools/resources/prompts; wire real backend only after server credentials |
| F5.3 streaming | Implementer 1 (odd) | Incomplete; query SSE currently wraps a completed generation rather than incremental provider chunks | Add streaming port/adapter method additively; preserve generate(); see ISSUE-0008 |
| F5.4 active index pointer | Implementer 1 (odd) | Incomplete; query runtime uses process-wide setting and ingest context assigns v1; tenants.active_index exists in DB | Resolve tenant-specific active index from DB and use same value for query + ingestion; see ISSUE-0007 |
| F9.1/F9.2/F9.6 CDK | Implementer 1 (odd) | CDK app absent from current master; EKS construct compatibility spike 0.5 remains | Isolate EKS construct; continue independent network/data stacks. No deploy/bootstrap |
| F9.3 Helm | Implementer 1 (odd) | Chart/templates and staging values present; render/acceptance pending | Do not recreate chart; add missing eval image/entrypoint details and render when toolchain exists |
| F11.1 OTel SDK/audit coverage | Implementer 1 (odd) | Partial W3C propagation/audit helper exists; no SDK exporter and incomplete MCP/ACL/SQL audit calls | Complete SDK spans and audit boundaries per ISSUE-0010 |
| F11.2 quotas | Implementer 2 (even) | Implementation merged to master; acceptance pending disposable Redis/full-suite validation | Feature branch feat/rag-mvp-even-11-2 is now 2 commits behind master with no unique commits; continue new even tasks from latest master |

### Branch coordination / Điều phối branch

- Current master at review start: be206ad12fc3c0f5b30bc2125bd9866d117ec9b0.
- No open pull requests were found.
- F11.2 quota implementation from feat/rag-mvp-even-11-2 has since been merged into master; that feature branch is now 2 commits behind master with no unique commits.
- feat/rag-mvp-implementer-1-latest is 23 commits behind master and has no unique commits relative to master. Start future odd-task work from latest master rather than this stale branch.
- feat/rag-pdf-parser-implementer-1 is diverged (61 commits ahead, 37 behind common base). Do not merge it wholesale. If any unique odd-task work remains, inspect and reapply only missing Implementer 1-owned paths onto a fresh branch from latest master, preserving already-merged files and Implementer 2 work.
- Continue odd/even ownership by task ID. Shared rag-contracts changes require architect coordination; do not make conflicting parallel edits.

### Architecture decision / Quyết định kiến trúc

Added docs/architecture/ADR-0001-unblock-contracts.md and updated ISSUE-0002, ISSUE-0003, ISSUE-0004, ISSUE-0005, ISSUE-0006, ISSUE-0007, ISSUE-0008, ISSUE-0010 and ISSUE-0011 with bilingual implementation contracts and explicit handoffs.

Đã thêm docs/architecture/ADR-0001-unblock-contracts.md và cập nhật ISSUE-0002, ISSUE-0003, ISSUE-0004, ISSUE-0005, ISSUE-0006, ISSUE-0007, ISSUE-0008, ISSUE-0010, ISSUE-0011 bằng hợp đồng triển khai song ngữ và hướng bàn giao cụ thể.

### Remaining external/environment blockers / Blocker bên ngoài/môi trường còn lại

1. Cognito RFC 8707 resource-indicator and audience behavior (task 0.3) must be verified by the operator; generic token-provider work can proceed meanwhile.
2. CDK EKS construct/kubectl handler compatibility (task 0.5) must be verified in the target toolchain; isolate this dependency.
3. No command-capable checkout/runner is attached to this GitHub-only session. Unit tests and all validation remain NOT RUN / DEFERRED by explicit instruction. No CI/workflow was re-enabled.
4. GitHub Actions administrative state is not verifiable via this connector. No workflow definitions exist in current master tree; do not claim repository Actions are explicitly disabled.


## Branch status correction — 2026-12-22 / Đính chính trạng thái branch — 2026-12-22

- F11.2 quota implementation is now included in master; the old Implementer 2 feature branch is 2 commits behind and has no unique commits. Do not continue F11.2 on that stale branch.
- Implementer 1's latest branch is 23 commits behind master with no unique commits. The older PDF parser branch remains diverged (61 ahead / 37 behind); reapply only verified missing odd-task changes onto a fresh branch from current master.
- F11.2 validation remains pending: unit tests and disposable Redis integration tests are still NOT RUN / DEFERRED.

- Implementation quota F11.2 đã có trên master; branch Implementer 2 cũ đang behind 2 commit và không có commit riêng. Không tiếp tục F11.2 trên branch cũ.
- Branch mới nhất của Implementer 1 đang behind master 23 commit và không có commit riêng. Branch PDF parser cũ vẫn diverged (ahead 61 / behind 37); chỉ apply lại các thay đổi task lẻ còn thiếu đã xác minh trên branch mới từ master hiện tại.
- Validation F11.2 vẫn pending: unit tests và disposable Redis integration tests vẫn NOT RUN / DEFERRED.


## Solution Architect review — 2026-12-22 (latest master 8dca29a)

- Re-inspected the recursive master tree, all tracked Markdown under `docs/`, the three draw.io diagrams, approved plan and architecture overview, ADR-0001, task ledger, issue records, QA records, contracts/OpenAPI, initial PostgreSQL migration, and the doc-service production entrypoint/service.
- Confirmed F2.1 is still absent on master: `DocumentService` owns in-memory dictionaries for documents, jobs, ACL, groups and tenant ACL versions; `main.py` constructs it without a repository; `rag-contracts/ports/interfaces.py` has no document repository port. Migration tables exist, but schema alone is not persistence.
- Current branch/PR facts: PR #18 (F3.4) is draft, 7 commits behind master; PR #20 (F2.4) is draft and stacked on the F3.4 branch rather than master; PR #22 (F1.3 provider) is draft, 1 commit behind master and currently reports mergeable=false. No PR was merged or rebased in this review.
- Implementer 1 branch `feat/rag-mvp-implementer-1-latest` has zero unique commits and is 31 commits behind master. Active Implementer 1 work is on PR #22; do not treat the stale branch as current work.
- F1.3 provider-neutral seam is present on PR #22, but F7.3 downstream query-api/doc-service wiring remains missing and task 0.3 issuer/resource-indicator compatibility is an operator dependency.
- F2.4 coordinator code is available on PR #20 against a stacked dependency; keep draft until F2.1 and F3.4 are integrated and the branch is refreshed. F3.4 is not on master and cannot satisfy the manifest FK prerequisite end-to-end yet.
- F5.4 active-index pointer, F5.3 true streaming, F9.1 CDK/EKS and F11.1 complete OTel/audit remain implementation work, not external blockers. F9.1's EKS construct selection depends on task 0.5 spike, but independent CDK network/data/observability work must not wait for it.
- F4.3/F6.3 CSV implementation, F8.2 provider hardening, F10.2 security coverage, F11.2 quota implementation remain acceptance/validation pending where tests or environment checks are authored but not executed.
- No tests, lint, type checks, builds, Helm/CDK commands, GitHub Actions or deployments were run. No workflow or cloud settings were changed.
- Handoffs and blocker status are detailed in [QA-0003](qas/QA-0003-solution-architect-blocker-review.md).

- Đã rà soát recursive tree của master, toàn bộ Markdown trong `docs/`, ba sơ đồ draw.io, plan/architecture gốc, ADR-0001, task ledger, issues, QA, contracts/OpenAPI, migration PostgreSQL và entrypoint/service của doc-service.
- Xác nhận F2.1 chưa có trên master: `DocumentService` vẫn dùng dictionary trong memory; production entrypoint chưa inject repository; contracts chưa có DocumentRepository port. Có bảng trong migration không đồng nghĩa đã có persistence.
- Trạng thái nhánh/PR: PR #18 draft và chậm master 7 commit; PR #20 draft, xếp lớp trên branch F3.4 chứ không base master; PR #22 draft, chậm master 1 commit và GitHub báo mergeable=false. Không merge/rebase PR nào trong lượt review.
- Branch `feat/rag-mvp-implementer-1-latest` không có commit riêng và chậm master 31 commit. Công việc Implementer 1 hiện thấy trên PR #22; không xem branch cũ là nhánh đang triển khai.
- F1.3 provider-neutral seam đã có trên PR #22; F7.3 wiring downstream vẫn thiếu và task 0.3 cần operator xác minh issuer/resource indicator.
- F2.4 coordinator có trên PR #20 nhưng đang phụ thuộc branch; giữ draft cho đến khi F2.1 và F3.4 tích hợp và branch được cập nhật. F3.4 chưa có trên master nên FK manifest chưa được giải quyết end-to-end.
- F5.4, F5.3, F9.1 và F11.1 vẫn là phần implementation còn thiếu; task 0.5 chỉ chặn lựa chọn EKS construct, không được chặn CDK network/data/observability độc lập.
- F4.3/F6.3, F8.2, F10.2 và F11.2 vẫn chờ acceptance/validation trong các môi trường phù hợp.
- Không chạy tests, lint, type checks, build, Helm/CDK, GitHub Actions hoặc deploy. Không sửa workflow/cloud settings.
- Handoff và trạng thái blocker chi tiết nằm trong [QA-0003](qas/QA-0003-solution-architect-blocker-review.md).


## Solution Architect delta review — 2026-12-22 (master c1e2a249; PR #24 observed)

- Latest master at this review is `c1e2a249bfe3e4555a01789623dbd31cb64d021f`. Implementer 1 has opened draft PR #24 from `feat/rag-mvp-implementer-1-f2-1-repository-port`, based directly on this master (head `d7d2c04d6ea62aba384b9d0c1399b424f3459710`; GitHub reports mergeable=true at inspection).
- PR #24 adds the shared async `DocumentRepository` port, immutable document/outbox/deletion records, migration 003 (per-document `acl_revision`, tenant-RLS outbox and deletion-operation table), and contract/migration test artifacts. This is meaningful F2.1 foundation progress, but **not a completed F2.1 adapter**.
- F2.1 remains IN PROGRESS / NOT ACCEPTED: PostgreSQL adapter, transaction implementations, production `DocumentService` injection, durable service reads/writes, and removal of in-memory production state remain outstanding. Do not mark task 2.1 or 2.3 complete.
- PR #24 contract review found missing explicit repository operations needed by the already-drafted F2.4 coordinator: atomic begin/authorize deletion and progress-step update/retry completion methods. The outbox claim method also needs a documented cross-tenant dispatcher security boundary; a tenant-RLS-only role cannot globally claim rows without an explicit tenant-scoped claim or narrowly scoped dispatcher role. See [QA-0004](qas/QA-0004-pr24-repository-contract-review.md).
- Current PR dependencies: PR #18 (F3.4) remains draft and depends on the F2.1 document-version row; PR #20 (F2.4) remains draft and is stacked on PR #18; PR #24 is the new direct-master F2.1 contract foundation. PR #22 (F1.3) remains draft and still requires separate F7.3 wiring plus operator verification of task 0.3.
- Implementer 1: address QA-0004 on PR #24, then continue the PostgreSQL adapter and production wiring. Implementer 2: rebase/apply PR #18/#20 work onto the shared contract after its method surface is agreed; do not create a parallel repository. Keep old-version manifest cleanup and end-to-end deletion gates.
- Validation remains NOT RUN / DEFERRED. No tests, CI, static checks, builds, migrations, deployments or cloud operations were executed.


## Solution Architect review — 2026-12-22 (master e1dd08d; PRs #23/#25/#26)

- Inspected latest master, recursive docs tree, task ledger, all tracked issue/QA/architecture records, approved RAG plan, architecture overview, three draw.io diagrams, and current open PR metadata/diffs.
- PR #24 is closed unmerged and superseded by PR #26. PR #26 is draft/open on current master and corrects QA-0004's atomic deletion lifecycle and tenant-scoped leased outbox contract. It remains contract/schema-only: PostgreSQL adapter, transaction bodies, production injection and behavioral integration coverage are missing. F2.1/F2.3 remain IN PROGRESS.
- PR #25 (F2.2) is draft/open but based on superseded PR #24. It contains a useful manifest-scoped ACL processor and Pinecone metadata update, but process-local `asyncio.Lock` does not provide cross-replica ordering. Refresh it onto PR #26 and add a tenant/document distributed lease/fencing contract before multi-replica rollout.
- PR #23 is the current refreshed F2.4 coordinator candidate, based on older master `c1e2a249`. Its private `DeletionRepository` protocol does not match PR #26 `DocumentRepository`; shared deletion-context and atomic CSV cleanup methods are missing. Implementer 1 owns the shared contract; Implementer 2 must adapt the coordinator and remove duplicate persistence abstraction.
- PR #18 (F3.4) remains draft on an older base; manifest FK depends on durable document-version creation. PR #20 is the older stacked F2.4 branch; prefer PR #23 refresh and do not merge #20. PR #22 (F1.3) remains draft on older master; F7.3 wiring and operator task 0.3 remain separate.
- **Implementer 1 (odd):** PR #26 contract corrections; add shared deletion context/CSV cleanup and ACL sync distributed lease/fencing; bind idempotency key to tenant+doc; implement PostgreSQL adapter, transaction semantics, production injection and behavioral coverage. Continue independent F5.3/F5.4/F9/F11.1 tasks.
- **Implementer 2 (even):** refresh PR #25 onto the agreed PR #26 contract; implement distributed ACL guard and production dispatcher/consumer wiring. Refresh PR #23 onto the same shared port, remove its parallel DeletionRepository, preserve exact manifest and S3-last semantics. Continue independent even tasks. Keep F3.4 FK intact and old-version cleanup explicit.
- External/operator dependencies: task 0.3 Cognito RFC 8707/resource/audience verification (or documented Keycloak fallback); task 0.5 EKS CDK construct compatibility only gates EKS-specific choice, not independent CDK network/data/observability work.
- Validation: **NOT RUN / DEFERRED**. No tests, migrations, static checks, lint, type checks, builds, GitHub Actions or deployments were run. No workflow was re-enabled or modified.
- Detailed findings and handoffs: [QA-0005](qas/QA-0005-current-pr-dependency-review.md).

- Đã rà master mới nhất, docs tree, task ledger, issues/QA/architecture, plan RAG, kiến trúc tổng thể, ba sơ đồ draw.io và metadata/diff các PR đang mở.
- PR #24 đã đóng không merge và được thay bằng PR #26. PR #26 đã sửa contract theo QA-0004 nhưng mới là contract/schema; adapter PostgreSQL, transaction, production injection và behavioral integration còn thiếu. F2.1/F2.3 vẫn IN PROGRESS.
- PR #25 F2.2 vẫn dựa trên PR #24 cũ. Processor có xử lý manifest và cập nhật Pinecone nhưng `asyncio.Lock` chỉ khóa một process, không bảo vệ liên replica. Cần chuyển sang PR #26 và thêm distributed lease/fencing.
- PR #23 là coordinator F2.4 được refresh từ master cũ `c1e2a249`. Protocol riêng không khớp DocumentRepository PR #26; shared deletion-context và atomic CSV cleanup còn thiếu. Implementer 1 bổ sung shared contract; Implementer 2 chuyển coordinator sang port chung.
- PR #18 F3.4 còn draft, FK manifest phụ thuộc document-version bền vững. PR #20 là branch F2.4 stacked cũ; ưu tiên PR #23, không merge #20. PR #22 F1.3 còn draft trên master cũ; F7.3 và task 0.3 là dependency riêng.
- **Implementer 1 (task lẻ):** hoàn thiện PR #26, thêm deletion context/CSV cleanup và ACL lease/fencing; bind idempotency tenant+doc; làm PostgreSQL adapter, transaction, production injection và behavioral coverage. Tiếp tục task độc lập F5.3/F5.4/F9/F11.1.
- **Implementer 2 (task chẵn):** chuyển PR #25 sang contract PR #26; làm distributed ACL guard và dispatcher/consumer production. Chuyển PR #23 sang shared port, bỏ DeletionRepository riêng, giữ manifest exact và S3-last. Tiếp tục task chẵn độc lập; giữ FK F3.4 và old-version cleanup.
- Dependency operator: task 0.3 xác minh Cognito RFC 8707/resource/audience hoặc Keycloak fallback; task 0.5 chỉ chặn lựa chọn EKS construct, không chặn CDK network/data/observability độc lập.
- Validation **NOT RUN / DEFERRED**. Không chạy tests, migrations, static checks, lint, type check, build, GitHub Actions hoặc deployment. Không sửa/re-enable workflow.
- Findings/handoff chi tiết: [QA-0005](qas/QA-0005-current-pr-dependency-review.md).

## Branch freshness correction — 2026-12-22 / Đính chính độ mới của branch

After the architecture/issue/ledger commits above, compared each active PR head against the latest master HEAD `8346521dd8f6f8f4da6765e6bab0026de4427112`:

| PR | Task | Ahead / Behind master | Current note |
|---|---|---:|---|
| #26 | F2.1 | 6 / 6 | Diverged; GitHub currently reports mergeable=false. Refresh from latest master preserving only F2.1-owned paths. |
| #23 | F2.4 | 5 / 9 | Diverged; mergeable=false. Refresh only coordinator/test paths after the shared contract is settled. |
| #18 | F3.4 | 16 / 22 | Diverged; keep draft, preserve FK and reapply only F3.4-owned paths after F2.1. |
| #22 | F1.3 | 16 / 16 | Diverged; mergeable=false. Refresh auth-owned paths and retain task 0.3 as operator dependency. |
| #25 | F2.2 | 14 / 9 relative to PR #26 | Stacked on superseded PR #24 branch; do not merge. Reapply only F2.2-owned paths onto the refreshed F2.1 contract. |

PR #20 remains stacked on PR #18 and is not the refreshed F2.4 candidate; PR #23 supersedes it for current review. No branch was rebased or force-pushed by the Solution Architect. Re-check refs before every subsequent edit because Implementers may push concurrently.

So sánh sau các commit kiến trúc/issue/ledger với master mới nhất `8346521dd8f6f8f4da6765e6bab0026de4427112`:

| PR | Task | Ahead / Behind master | Ghi chú hiện tại |
|---|---|---:|---|
| #26 | F2.1 | 6 / 6 | Diverged; GitHub hiện báo mergeable=false. Refresh từ master mới nhất, chỉ giữ path F2.1. |
| #23 | F2.4 | 5 / 9 | Diverged; mergeable=false. Chỉ refresh coordinator/test sau khi shared contract thống nhất. |
| #18 | F3.4 | 16 / 22 | Diverged; giữ draft, giữ FK và chỉ apply path F3.4 sau F2.1. |
| #22 | F1.3 | 16 / 16 | Diverged; mergeable=false. Refresh path auth và giữ task 0.3 là dependency operator. |
| #25 | F2.2 | 14 / 9 so với PR #26 | Đang stacked trên branch PR #24 đã superseded; không merge. Apply lại riêng path F2.2 lên contract F2.1 đã refresh. |

PR #20 vẫn stacked trên PR #18, không còn là candidate F2.4 đã refresh; PR #23 thay thế cho review hiện tại. Solution Architect không rebase/force-push branch nào. Luôn kiểm tra lại refs trước mỗi chỉnh sửa vì Implementer có thể push đồng thời.


## Solution Architect run — 2026-12-22 08:06 +07 / Lượt Solution Architect — 2026-12-22 08:06 +07

- Latest inspected master remains `17a943aa2815e8f7ef087b0b8dc23dac74f418d6`. Active PR #27 is the current F2.1 shared-contract candidate, branch `feat/rag-mvp-implementer-1-f2-1-shared-contract-v3`, HEAD `a712905c31d699bbc295a0373c6b09aace52f8ab`, based exactly on current master; compare is 6 ahead / 0 behind. It supersedes PR #26 for review; PR #26 remains open but stale.
- PR #27 adds immutable `DeletionContext`, atomic CSV cleanup and progress contract, tenant+document idempotency binding, per-document ACL sync lease/fencing-token contract, additive migration 003 with FORCE RLS, and contract-test source. This is material contract progress, but NOT the F2.1 durable implementation: no PostgreSQL adapter, executable transaction methods, production `DocumentService` injection, or behavioral PostgreSQL coverage is present in this PR.
- PR #25 (F2.2) remains based on superseded PR #24, and its own description acknowledges only process-local serialization; it must be reapplied to PR #27's shared port and consume the lease/fence. PR #23 (F2.4) is 5 ahead / 12 behind master and mergeable=false; refresh only coordinator/test paths and consume `DeletionContext` + `delete_csv_dataset_atomic`. PR #18 (F3.4) remains draft and its version FK must not be bypassed. PR #22 (F1.3) remains draft and depends on task 0.3 issuer/operator verification for production selection.
- F2.1 next steps: implement adapter transactions for document/version/ACL/job/outbox, deletion operation, CSV cleanup and lease acquisition/renew/validate/release; enforce tenant context in every transaction; inject adapter in production app; retain in-memory adapter only for tests; make idempotency conflict explicit. Do not mark 2.1/2.3 complete yet.
- F2.2 safety decision: PostgreSQL lease + fencing token serializes cooperative workers, but Pinecone metadata update is an external side effect without a conditional compare-and-set on the token. A lease check immediately before a batch cannot cancel an already in-flight stale request. Therefore lease/fence is an ordering guard, not a claim of atomic fencing at Pinecone. After every batch, re-read current ACL revision; if it advanced or lease ownership was lost, do not ack the old event and enqueue/retry a latest-state reconciliation. Authoritative retrieval post-check remains the hard security boundary for revocation. This gives eventual metadata convergence without claiming zero stale-write window.
- F2.4 may continue coordinator work against shared port/fakes; end-to-end remains blocked until F2.1 adapter + production wiring and F3.4 durable manifest/version are integrated. F2.4 must not own SQL or define another repository abstraction.
- Independent work remains actionable: odd tasks F5.3/F5.4/F11.1 and non-EKS CDK foundations; even tasks F4.3/F6.3/F8.2/F10.2/F11.2. Task 0.3 is an operator dependency only for Cognito RFC 8707 selection; Keycloak fallback remains the documented choice if Cognito cannot satisfy it. EKS construct spike 0.5 must not block unrelated CDK foundations.
- Validation: **NOT RUN / DEFERRED**. No tests, migrations, CI, lint, type checks, builds, Helm/CDK validation, deployment or cloud operation executed. No workflows changed.


## Solution Architect review — PR #29 adapter progress (2026-12-22)

- Latest inspected master before documentation writes: `bf873025c3e48fc4c6eb522914df6d2d689a3eb5`.
- PR #29 `feat/rag-mvp-implementer-1-f2-1-postgres-adapter` HEAD `60b76790a6465253ec9a088ff15d6c6d6becc4c4`, 14 ahead / 0 behind master at review, draft/open. It adds a real partial PostgreSQL adapter slice; this is material F2.1 progress, but not F2.1 acceptance.
- Remaining F2.1/F2.3 work: complete_upload + transactional job/outbox; ACL update + document revision + tenant epoch + outbox; principal-group methods; outbox claim/ack/release; distributed ACL lease; deletion lifecycle/context/CSV cleanup; production build_app()/DocumentService injection; behavioral PostgreSQL coverage.
- PR #25 F2.2: 14 ahead / 19 behind master, diverged; diff contains F2.1-owned port/migration/contract tests. Reapply only F2.2-owned paths to PR #29's shared contract.
- PR #23 F2.4: 5 ahead / 19 behind master, diverged; reapply coordinator/tests only, no duplicate DeletionRepository.
- PR #18 F3.4: 16 ahead / 32 behind master, diverged; reapply manifest worker files only, preserve document-version FK and old-version cleanup.
- PR #27 is contract-only and superseded as current F2.1 integration candidate by PR #29; do not merge both independently.
- QA-0007 records the review. Unit/contract/integration tests, migrations, static checks, builds, CI, infrastructure validation and deployment remain NOT RUN / DEFERRED.


## Latest branch comparison refresh — 2026-12-22

After the documentation commits, current master is `ba677eaa214cdb18c63461208fbcf4849fa8b975`. Current compare results:

| PR | Task | Ahead / Behind master | State |
|---|---|---:|---|
| #29 | F2.1 adapter | 14 / 7 | diverged |
| #25 | F2.2 ACL sync | 14 / 26 | diverged |
| #23 | F2.4 deletion | 5 / 26 | diverged |
| #18 | F3.4 manifest | 16 / 39 | diverged |
| #22 | F1.3 OAuth | 16 / 33 | diverged |

The behind counts include the Solution Architect documentation commits. Recheck live refs before any branch refresh; do not force-push. PR #29's earlier 14 ahead / 0 behind was true at the moment of source review, before these documentation commits. All validation remains NOT RUN / DEFERRED.


- Final comparison refresh was captured against master `6d775685f2872e0dad9c6f235de43cab402b5c3f` immediately before this ledger commit. The ledger commit itself advances master; all implementers must recheck live refs immediately before refreshing. No force-push.


## Solution Architect coordination — code-only phase (2026-12-22) / Điều phối Solution Architect — giai đoạn code-only (2026-12-22)

- Current master at start of review: `48c69d4686b3deca70a54870982b8bb9a1634ee3`. PR #30 is the active F2.1 candidate, 15 ahead / 0 behind master; it adds transactional upload/outbox, ACL mutation/revisions/outbox, principal groups, outbox claims and ACL lease/fencing. Its shared port declares seven deletion methods not yet implemented by the adapter; production main/service still use in-memory state. F2.1/F2.3 remain IN PROGRESS.
- Implementer 1: continue PR #30; implement deletion adapter methods and production DocumentService/build_app injection. Then continue independent odd tasks F1.3/F7.3, F9.1/F9.2/F9.3/F9.5/F9.6 and F11.1 without waiting for operator-only spikes except provider/construct selection.
- Implementer 2: refresh F2.2 PR #25, F2.4 PR #23 and F3.4 PR #18 by creating fresh branches from PR #30 and reapplying only even-task-owned files. F2.2 consumes transactional ACL/outbox/lease methods; F2.4 consumes shared deletion port; F3.4 uses shared manifest contract and keeps document-version FK. Then continue F5.4 SSE/cache and any remaining even-task code after inspecting master.
- **Task ownership correction:** plan §2.2 is authoritative by final numeric component. F5.3 (rerank/prompt/generate/citation) is Implementer 1; F5.4 (SSE/cache key) is Implementer 2. Incremental streaming and tenant active-index/cache query integration are F5.4. Implementer 1 owns only F2.1 tenant active-index repository persistence.
- No runnable environment exists. Both implementers must continue interfaces/contracts/schemas/code and author tests/fakes only. No test, lint, type-check, build, Docker Compose, migration, CI, Helm/CDK validation, deployment or cloud command may execute. Validation remains **NOT RUN / DEFERRED**.
- QA/handoffs: [QA-0008](qas/QA-0008-code-only-implementation-coordination.md). Current task details: [ISSUE-0002](issues/ISSUE-0002-doc-service-persistence.md), [ISSUE-0006](issues/ISSUE-0006-acl-vector-metadata-sync.md), [ISSUE-0007](issues/ISSUE-0007-active-index-pointer.md), [ISSUE-0008](issues/ISSUE-0008-true-streaming-provider-responses.md), [ISSUE-0011](issues/ISSUE-0011-document-deletion-cascade.md), [ISSUE-0012](issues/ISSUE-0012-acl-metadata-sync-worker.md).
- Three approved draw.io diagrams were inspected; no topology/sequence boundary changed, so they remain unchanged.
- Tests, migration execution, static/type/lint/build, CI, Helm/CDK, deployment/cloud: **NOT RUN / DEFERRED**. No PR merged; no workflow or schedule cadence changed.


## Live branch refresh after SA coordination — 2026-12-22 / Refresh branch sau điều phối SA

- Latest master after documentation updates: `6eb0b132d2bb6b2e1ac7eaa4a2e1eb89dbfbc1e4`.
- Live compares: PR #30 F2.1 = 15 ahead / 10 behind; PR #25 F2.2 = 14 / 37; PR #23 F2.4 = 5 / 37; PR #18 F3.4 = 16 / 50; PR #22 F1.3 = 16 / 44. These are diverged branches; the behind counts include the SA documentation commits. Refresh/reapply only owned paths; never force-push.
- PR #30's last PR metadata fetch reports mergeable=false after master advanced. Keep draft and unmerged. The branch is still the active F2.1 candidate; its code progress is described in QA-0008.
- Implementer 1 schedule is active. Implementer 2 schedule is paused; a resume attempt was rejected because the account currently allows only 3 scheduled tasks. No schedule cadence or other automation was changed. SA has posted explicit task handoffs on PR #30/#25/#23/#18/#22 and published QA-0008. Resume Implementer 2 only when a scheduled-task slot is available; do not pause another user schedule to make room.
- No runtime environment: continue code/interface/test-source work only. All execution/validation remains **NOT RUN / DEFERRED**.


## Solution Architect live reconciliation and task allocation — 2026-12-22 / Đối chiếu trực tiếp và phân công task của Solution Architect

- Latest master reviewed: `2e8ea05da31ddd689642454be1c4a23893aa5952`; QA-0009 added in `9697605987d3acd38fa92ef9c8b1200ca9277cc1`.
- Current compares: PR #30 F2.1 = 15 ahead / 12 behind; PR #25 F2.2 = 14 / 39; PR #23 F2.4 = 5 / 39; PR #18 F3.4 = 16 / 52; PR #22 F1.3 = 16 / 46. All feature branches diverged; reapply owned paths only, never force-push.
- `feat/rag-mvp-code-first` is 72 ahead / 79 behind and mixes historical docs and multiple implementation paths. It is not a safe integration base; do not merge wholesale.
- Implementer 1 (odd): primary queue F2.1/F2.3 on PR #30 — implement seven existing deletion adapter methods and production `build_app()/DocumentService` injection; then F1.3/F7.3, F5.3, F11.1/F9. Do not redesign the shared port without evidence of a concrete gap.
- Implementer 2 (even): next safe task F5.4 on fresh branch `feat/rag-mvp-even-f5-4-query-sse`, created from PR #30 HEAD `82ee291435566d50e9242fcddcc59d246ce462e9`. Owned paths: query-api SSE/orchestration/tests and ISSUE-0007/0008 only. No doc-service repository paths.
- I2 follow-on queue: F3.4 manifest worker integration; F2.4 deletion coordinator; F2.2 ACL worker after F3.4 and F2.1 outbox/lease integration. Reapply only owned paths from old PRs #18/#23/#25; never copy stale shared port/migration/ledger files.
- I2 automation remains paused; no schedule was modified. Keep handoff durable in QA-0009 and PR comments until an existing scheduled run is available.
- No environment exists. Tests, migrations, static checks, build, CI, Helm/CDK, deployment/cloud are **NOT RUN / DEFERRED**. No PR merged.


## Final branch compare after SA documentation commits — 2026-12-22 / Đối chiếu cuối sau commit tài liệu SA

Master after this SA cycle is `30ba348436443358d5f2aeaaf1edb0f8b4adba92`. Rechecked comparisons: PR #30 F2.1 15/19; PR #25 F2.2 14/46; PR #23 F2.4 5/46; PR #18 F3.4 16/59; PR #22 F1.3 16/53; new I2 F5.4 branch 15/19. The F5.4 branch inherits PR #30 commits and has no F5.4 code yet. Treat it as an isolated work base only. Before I2 pushes, recheck PR #30 head to avoid diverging from I1's refreshed implementation. No merge/force-push.


## F5.4 source review and contract decision — QA-0010 / Rà soát source F5.4 và chốt contract — QA-0010

- Inspected `feat/rag-mvp-code-first` query-api, cache-key helper, `TenantConfigStore`/PostgreSQL read projection, provider interfaces/adapters and tests. Branch is 72 ahead / 79 behind latest master at initial comparison; do not merge wholesale.
- Existing source has per-tenant active-index resolution and SHA-256 principal cache identity, but SSE waits for complete `service.query()` and emits the full answer as one `delta`; `LlmProvider` and OpenAI/Anthropic/Bedrock adapters expose only `generate()`.
- QA-0010 decision: `DocumentRepository.set_active_index()` is sole write-side; `TenantConfigStore` remains a read-only projection over the same tenant row with `rag_readonly` + transaction-local tenant RLS. Production query-api must require the projection; static active-index fallback is test-only.
- I2 owns additive typed async streaming contract (`LlmStreamDelta` + one successful `LlmStreamFinal`), provider adapters, query-api SSE/cancellation and cache of completed results only. Preserve existing `generate()` API. See QA-0010 and updated ISSUE-0007/0008.
- Tests are authored only; all execution remains **NOT RUN / DEFERRED**.


## Solution Architect live coordination — 2026-12-22, PR #32 and QA-0011

- Current master inspected: `dddb17396002a30ebda05cf6af86c393fdd504ea`. Open PR inventory includes #32 (I1 F2.1/F2.3), #25 (I2 F2.2), #23 (I2 F2.4), #18 (I2 F3.4), #22 (I1 F1.3), and unrelated #31 mobile foundation.
- PR #32 is 32 ahead / 0 behind master, draft/open, GitHub mergeable=true. Source includes shared port, PostgreSQL adapter, all seven deletion methods, durable DocumentService and production build_app injection. Tests/migration/runtime were not executed.
- Found outbox routing gap: claim_outbox claims all event types while ingest and ACL workers are separate. QA-0011 and ADR-0001 §14 require a non-empty event_type argument and SQL filter. I1 owns port/adapter/doc-service/tests; I2 owns ACL consumer call.
- PR #25's processor still uses process-local asyncio.Lock, not the shared distributed lease. I2 must adopt acquire/validate/release lease and recheck lease/revision before and after each bounded vector batch; no ack on lease loss/revision change.
- I1 next: finish event-type-scoped outbox in PR #32; then fresh-master F1.3/F7.3 auth-owned files from PR #22. Continue F5.3, F11.1 and independent F9 network/data work without touching I2-owned stream paths.
- I2 next: F5.4 on a fresh master branch using only query-api/cache/provider-stream files; then F3.4; then F2.2 lease-aware worker; then F2.4 shared-port coordinator. Independent even tasks may continue in their own paths.
- Do not merge stale PR #25/#23/#18 branches wholesale. No force-push, workflow change or schedule change.
- Tests, migrations, lint, type-check, builds, CI, IaC rendering, deployments and cloud operations remain **NOT RUN / DEFERRED**.


## Branch freshness after QA-0011 — 2026-12-22

Master HEAD: `63726568852c3d219287982c7e33722ffa1eb860`.

| Workstream | PR/branch | Ahead / Behind | Current action |
|---|---|---:|---|
| I1 F2.1/F2.3 | PR #32 | 32 / 7 | Refresh branch; add required event_type filter to claim_outbox, adapter and doc-service; retain source changes |
| I2 F2.2 | PR #25 | 14 / 60 | Do not merge/rebase wholesale; process-local lock is insufficient; reapply owned worker/Pinecone/tests and add shared lease |
| I2 F2.4 | PR #23 | 5 / 60 | Reapply coordinator/tests only after F2.1 + F3.4 source contracts stable |
| I2 F3.4 | PR #18 | 16 / 73 | Reapply manifest worker/tests onto stable shared port; keep FK |
| I1 F1.3/F7.3 | PR #22 | 16 / 67 | Fresh-master auth-only reapplication after PR #32 event routing fix |
| I2 F5.4 | `feat/rag-mvp-even-f5-4-query-sse` | 15 / 33 | Current branch has no F5.4-owned source paths; fresh master branch and reapply only query-api/cache/provider-stream paths |

The I2 F5.4 branch is not a PR candidate: its compare against master contains inherited F2.1 files only and no F5.4 implementation. Do not carry those shared F2.1 files into an I2 PR.

Branch F5.4 của I2 chưa phải candidate PR: compare với master chỉ chứa file F2.1 kế thừa và không có implementation F5.4. Không mang các file shared F2.1 đó vào PR của I2.


Final compare after SA docs commits: master `16e76f87f8ffb95dbc82d9c56c6ee4986bdc35ab`; PR #32 32/9, PR #25 14/62, PR #23 5/62, PR #18 16/75, PR #22 16/69, I2 F5.4 work branch 15/35 (ahead/behind). These are branch graph counts only. Refresh safely; no force-push and no runtime validation.


## Live SA cycle — PR #33/#34 and F7.3 identity delegation — 2026-12-22

- Latest master rechecked before edits: `b56f5f76308be78e1dbf76d95aaea6645f508909`. New PRs: #33 (I1 F2.1 outbox routing), #34 (I1 F1.3 Client Credentials + F7.3 escalation), #31 (separate mobile foundation). Compare: #33 10 ahead/0 behind; #34 9 ahead/0 behind; #31 21 ahead/16 behind (diverged). All draft/unmerged.
- PR #33 replaces PR #32 as fresh-master F2.1/F2.3 candidate. Source review confirms required non-empty event_type, SQL filter before SKIP LOCKED, ingest-only doc-service dispatcher and event-isolation test source. I1 owns port/migration/doc-service; I2 only calls `claim_outbox(event_type="document.acl.sync.requested")`.
- PR #34 provides provider-neutral Client Credentials with RFC 8707 resource, scopes, Basic/Post auth, expiry skew, single-flight refresh and separate QUERY_API_RESOURCE_URL. F1.3 progresses without operator task 0.3; that task gates only issuer-specific Cognito choice.
- F7.3 explicit escalation resolved in QA-0012 / ADR-0001 §15: dual credential request (server-owned Client Credentials bearer + separate RS256 short-lived signed identity assertion); assertion carries verified sub/tenant_id/allowlisted user scopes, fixed MCP iss, query-api aud, iat/nbf/exp <=60s, random jti, act.sub. Query-api validates both independently and enforces one-time jti with Redis SET-NX (fail-closed 503 on replay-store outage). No user bearer forwarding, unsigned headers, groups or acl_version in assertion. I1 owns signer/verifier/config/outbound wiring/tests; I2 has no auth file ownership.
- I1 queue: (1) keep PR #33 as F2.1/F2.3 candidate and finish source review/hardening; (2) continue PR #34 F1.3 + implement F7.3 per QA-0012; (3) F5.3; (4) F11.1 and independent F9 network/data/observability source.
- I2 queue: (1) F5.4 incremental SSE + tenant active-index/cache on fresh master branch, query-api/cache/provider-stream paths only; (2) F3.4 manifest worker on shared F2.1 contract; (3) F2.2 ACL worker with event-type outbox + distributed lease; (4) F2.4 coordinator on shared deletion port; (5) independent F4.3/F6.3/F8.2/F10.2/F11.2.
- PR #31 mobile foundation is isolated and non-connected. No auth/chat/upload until PKCE, upload/list and SSE payload/transport contracts are approved. It is not in the current backend critical path.
- No runnable environment: source/contracts/schema/test authoring continues. Tests, migrations, lint, type-check, build, CI, Helm/CDK validation, deployment and cloud operations remain **NOT RUN / DEFERRED**. No workflows, automation schedules or cadence changed; no PR merged or force-pushed.


## Solution Architect live review — PR #35 and F7.2 backend gap — 2026-12-22 / Review trực tiếp PR #35 và khoảng trống F7.2

- Current master before this documentation update: `321ed2ce2c9e52003948bf43db064cdcb6d62ec7`. Current open PR inventory includes #35 (I1 F1.3/F7.3 auth), #34 (I1 Client Credentials predecessor), #33 (I1 F2.1/F2.3 outbox routing), #25 (I2 F2.2), #23 (I2 F2.4), #18 (I2 F3.4). PR #35 supersedes #34 for combined auth integration; PR #34 remains a predecessor/source reference, not a second integration target.
- PR #35 branch `feat/rag-mvp-implementer-1-f7-3-identity-assertion` compares 29 ahead / 0 behind current master. Changed paths include Client Credentials provider, identity assertion signer/verifier, downstream auth header builder, query-api identity validation, settings and authored tests. PR body explicitly states the MCP capability registry still uses `UnavailableMcpBackend`; the F7.3 concrete backend is therefore incomplete.
- **I1 odd queue:** (1) finish PR #35 auth review/hardening only; keep QA-0012 requirements; (2) continue F2.1/F2.3 on PR #33, but recheck current head and refresh only if required; (3) F5.3; (4) F11.1 and independent F9 infrastructure source. Do not add speculative PDF/CSV routes to PR #35.
- **I2 even queue:** (1) F5.4 incremental SSE/tenant-aware cache remains the next independent priority; (2) F3.4 manifest; (3) F2.2 ACL worker; (4) F2.4 deletion coordinator; (5) F7.2 MCP capability/backend source after exact approved downstream mapping is located. I2 may prepare typed registry interfaces and fail-closed metadata now, but must not invent PDF/CSV routes, DTOs or URI templates. Query calls may map only to the existing documented `POST /v1/query` contract.
- F7.2 acceptance: exactly four approved tools, three resources and two prompts; each maps to a documented input/output schema, scope, tenant derivation and downstream operation. Do not advertise a capability backed by `UnavailableMcpBackend`. Auth delegation remains I1-owned; I2 must consume its shared client/header contract rather than implement another credential cache.
- QA-0013 and ISSUE-0004 record this split. Existing QA-0012 remains the source of truth for dual-credential security; no duplicate auth decision was introduced.
- All source tests and execution-dependent checks remain **NOT RUN / DEFERRED**. No test/build/lint/type-check/migration/CI/Helm/CDK/deployment/cloud operations were run. No PR merged, no force-push, no workflow or schedule changes.


## QA-0013 source contract follow-up — 2026-12-22 / Bổ sung contract source QA-0013

- Source inspection confirmed the master MCP registry already defines exactly four tools (`search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`), three resource templates (`rag://docs/{doc_id}/metadata`, `rag://docs/{doc_id}/page/{page_number}`, `rag://csv/{dataset_id}/schema`) and two prompts (`analyze_with_citations`, `reconcile_pdf_vs_csv`). Its typed `McpBackend` port has seven methods.
- PR #35 adds downstream signer/provider/verifier but still constructs `McpCapabilities(UnavailableMcpBackend())`; `app.state.downstream_auth` is not yet consumed. F7.3-auth is a substantial code slice, not end-to-end completion.
- Existing doc-service routes cover upload, completion, status, ACL update and internal ACL/access/ingest-context only. They do not cover source listing, document metadata/page or CSV schema. Query-api `POST /v1/query` returns SSE and is not a typed replacement for the MCP search methods. Exact downstream DTO/route contract is therefore a real source gap, not an operator credential dependency.
- I1 odd: keep PR #35 focused on F1.3/F7.3 auth and resolve source review findings; separately continue F2.1/F2.3 PR #33, then F5.3, F11.1 and independent F9 source. Do not add speculative routes to PR #35.
- I2 even: F5.4 remains next primary independent task; then F3.4, F2.2, F2.4. F7.2 is the next MCP backend task after/alongside F5.4: implement typed shared DTOs first, then concrete backend adapters for the seven existing methods. Keep ownership in MCP/query-api/doc-service integration paths and avoid I1 auth signer/verifier/token-provider files or I1 F2.1 repository adapter. Use QA-0012 dual-auth headers; never accept tenant_id from tool arguments. Add doc-service ACL checks to any new internal metadata/page/list/schema routes.
- F7.2 acceptance: all four tools, three resource templates and two prompts resolve through a concrete backend; typed bounded request/response schemas; verified tenant context only; per-resource ACL checks; citations/items preserve source identity; upstream errors map without leaking secrets; no capability is advertised as available while backed by UnavailableMcpBackend.
- Validation remains **NOT RUN / DEFERRED**. No tests/build/lint/type-check/migrations/CI/Helm/CDK/deployment/cloud operations. No PR merge, force-push, workflow or schedule change.


## Final live branch comparison after QA-0013 — 2026-12-22 / Đối chiếu branch cuối sau QA-0013

Master HEAD after SA documentation commits: `7512b51f93104b8727fc03211ed6e48d69db1d1e`.

| Workstream | PR / branch | Ahead / Behind master | Decision |
|---|---|---:|---|
| I1 F1.3/F7.3-auth | PR #35 | 29 / 6 | Active source candidate; refresh/reapply only auth-owned code and tests, preserve current master docs |
| I1 F2.1/F2.3 | PR #33 | 10 / 14 | Active F2.1 candidate; refresh/reapply only I1 repository/doc-service paths |
| I1 F1.3 predecessor | PR #34 | 9 / 14 | Superseded as integration target by #35; retain as source reference only |
| I2 F2.2 | PR #25 | Not re-compared this cycle | Stale source reference; reapply only ACL worker/Pinecone/tests |
| I2 F2.4 | PR #23 | Not re-compared this cycle | Stale source reference; reapply coordinator/tests only |
| I2 F3.4 | PR #18 | Not re-compared this cycle | Stale source reference; reapply manifest worker/tests only |

PR #35's changed files include stale copies of ISSUE-0004 and task-ledger; do not carry those documentation snapshots into any refresh. Preserve master QA/issue/ledger updates. No PR was merged and no force-push was performed.

PR #35 có thay đổi bản copy cũ của ISSUE-0004 và task-ledger; không mang snapshot tài liệu đó khi refresh. Giữ các QA/issue/ledger mới nhất trên master. Không merge PR và không force-push.


## SA escalation decision — F2.1 / Quyết định SA sau escalation F2.1 (2026-12-22)

- Reviewed Implementer 1's explicit escalation in draft PR #37 and QA-0014. The reported 10-ahead / 15-behind comparison is confirmed for PR #33 branch `feat/rag-mvp-implementer-1-f2-1-outbox-routing` against master `2402d5945c30dfb6302e4ff914526eb857985919`; merge base is `b56f5f76308be78e1dbf76d95aaea6645f508909`.
- SA chose option A and published exact nine-path reapplication instructions in [QA-0015](qas/QA-0015-f2-1-reconciliation-decision.md). Direct comparison of the four overlapping doc-service files found no master-only behavior that requires preserving over the PR implementation: PR app.py contains async durable calls and principal-groups route; main.py injects PostgresDocumentRepository; service.py replaces in-memory persistence; pyproject adds psycopg.
- I1: create a new branch from the latest master SHA immediately before work; reapply only the nine QA-0015 source/test paths; omit stale QA/ledger files; stop on any newly introduced master-only hunk. Keep F2.1/F2.3 in progress.
- I2: continue independent F5.4 on PR #36; do not wait for F2.1 runtime and do not touch I1 doc-service/repository paths. PR #36 source adds provider streaming, SSE sequencing, cancellation, tenant active-index projection and cache isolation. F3.4/F2.2/F2.4 remain next even tasks with shared-port dependencies.
- Validation remains **NOT RUN / DEFERRED**. No tests, builds, lint, type-check, migrations, CI, Helm/CDK validation, deployments or cloud operations were run.


## SA live reconciliation — fresh-master PR candidates #39, #38 and #40 (2026-12-22)

Master base inspected: 8e300fcc64d2354d85df608967000d36aec80d86. Branch comparisons show PR #39 (F2.1/F2.3) 9 ahead / 0 behind, PR #38 (F5.4) 17 ahead / 0 behind, and PR #40 (F11.1) 37 ahead / 0 behind at comparison time. These are source candidates only; all remain draft/unmerged and validation remains NOT RUN / DEFERRED.

- I1 F2.1/F2.3: PR #39 replaces PR #33 as fresh-master integration candidate and matches all nine QA-0015 paths. Continue full port/adapter/service call-site review and source tests for RLS, rollback, idempotency, outbox event filtering, deletion retries and production injection. Do not merge PR #33.
- I2 F5.4: PR #38 is the fresh-master candidate. Review typed provider stream terminal/error semantics, cancellation cleanup, SSE done-on-success, lazy quota accounting and tenant/principal/ACL/index cache identity. Keep generate() compatibility and read-only active-index projection.
- I1 F11.1: PR #40 adds OTel SDK/exporter and broad audit coverage. It overlaps PR #35 at services/mcp-server/rag_mcp_server/main.py. I1 must reconcile both diffs against master and preserve both auth wiring and audit wrapper; no whole-file overwrite. Botocore instrumentation remains disabled pending privacy review. Deletion audit depends on F2.1/F2.3.
- I1 odd queue: PR #39, PR #35, PR #40 (same-file integration owned by I1), then F5.3 and independent F9.
- I2 even queue: PR #38, then F3.4 manifest, F2.2 ACL worker and F2.4 deletion coordinator against the shared F2.1 port; F7.2 remains isolated from I1 auth files.
- QA-0016 is the current bilingual source-level coordination record. Earlier ledger snapshots naming PR #32/#33/#36 as active are superseded by #39/#38 for fresh-master work.

Không có môi trường chạy. Không chạy tests, build, lint, type-check, migration, CI, Helm/CDK validation, deployment hoặc cloud operations. Không thay đổi lịch automation/workflow; không force-push hoặc merge.


## Final branch freshness after QA-0016 updates / Độ mới branch cuối sau QA-0016

Master ref after QA-0016 and its freshness note: 640624b19044a91ffaa55e00b5b9c2280226c267. Latest compare immediately before this ledger update: PR #39 = 9 ahead / 5 behind; PR #38 = 17 ahead / 5 behind; PR #40 = 37 ahead / 5 behind. The behind commits are the SA documentation commits on master. Implementers must refresh safely and preserve the latest master docs. No PR was merged or force-pushed.


## SA live coordination — current candidates #42, #38, #44, #43 and #41 (2026-12-22 16:05 +07:00)

Current master observed as `d71aa0f854b0ba046a4e26db745131145c1e4406` from GitHub compare results. The current source candidates and exact compare results are:

| Workstream | PR | Ahead / Behind master | Decision |
|---|---:|---:|---|
| I1 F2.1/F2.3 | #42 | 26 / 0 | Replaces #39 as current fresh-master candidate; review all 27 repository methods and transaction/RLS/deletion semantics. |
| I2 F5.4 | #38 | 17 / 7 | Refresh only query/provider/cache/test paths; omit stale ISSUE/ledger snapshots. |
| I1 F11.1 | #43 | 15 / 0 | Fresh-master observability candidate; integrate with auth source through PR #44's reviewed path, not whole-file replacement. |
| I1 F1.3/F7.3 + F11.1 integration | #44 | 57 / 7 | Integration candidate but diverged; do not merge as-is. Reapply owned auth + observability paths on latest master, preserve current docs. MCP backend remains unavailable, so F7.3 is not end-to-end complete. |
| I1 F9.1 | #41 | 12 / 0 | Independent network CDK foundation; no EKS until task 0.5 decision; no synth/deploy. |

I1 next: (1) source-review and close F2.1/F2.3 gaps on PR #42; (2) refresh the combined F1.3/F7.3/F11.1 source from #44 while preserving the audit wrapper and identity delegation, with no stale docs; (3) continue F9.1 network code and F5.3. I2 next: (1) refresh F5.4 PR #38 onto master; (2) F3.4 durable manifest using the shared port; (3) F2.2 distributed ACL worker; (4) F2.4 deletion coordinator; (5) F7.2 typed MCP backend/capability integration. No overlapping ownership: I1 owns auth, doc-service repository/migration and observability host integration; I2 owns query streaming, manifest/ACL/deletion workers and MCP concrete backend.

Acceptance remains source-review only until an environment exists. All tests, lint, type-check, builds, migrations, CI, Helm/CDK validation, deployment and cloud operations remain **NOT RUN / DEFERRED**. No PR is merged and no force-push is authorized.


## Final branch freshness after QA-0017 updates / Độ mới branch cuối sau cập nhật QA-0017

After the SA commits on master (latest commit `e1fe862ee6e48d3fdbffdcf3ecf296199ec9b141`), compare results are:

| PR | Workstream | Ahead / Behind | Required action |
|---|---|---:|---|
| #42 | I1 F2.1/F2.3 | 26 / 7 | Reapply only F2.1 source/test paths onto a clean branch from latest master; preserve current QA/issue/ledger. |
| #38 | I2 F5.4 | 17 / 14 | Reapply only F5.4 source/test paths onto latest master; omit stale docs. |
| #44 | I1 auth + F11.1 integration | 57 / 14 | Do not merge as-is; reapply auth/observability source paths onto latest master and reconcile MCP main.py deliberately. |
| #43 | I1 F11.1 | 15 / 7 | Source reference; integrate its owned paths with auth without whole-file replacement. |
| #41 | I1 F9.1 | 12 / 7 | Reapply network source only if branch freshness is required; keep EKS gated. |

The behind commits are SA documentation commits after the shared base, not a source-conflict diagnosis. Implementers must inspect latest master before any reapplication and stop on any new source hunk they cannot reconcile. No force-push or whole-file overwrite.



## SA coordination update — current master 50ac0cf / Cập nhật điều phối SA — master hiện tại 50ac0cf

Latest implementation inventory (2026-12-22 17:01 +07:00) shows these active candidates:

| Owner | Task | Current PR | Decision / next action |
|---|---|---:|---|
| I1 odd | F2.1/F2.3 | #42 | Still IN PROGRESS; refresh from current master and review 28 protocol/adapter methods, transaction-local RLS, outbox, deletion guards and production wiring. |
| I1 odd | F1.3/F7.3 + F11.1 | #44 | Current integrated source candidate; add QA-0018 Cognito scope mapper, preserve dual-auth + audit wrapper; F7.3 remains incomplete until I2 backend consumes downstream auth. |
| I1 odd | F9.1/F9.2 | #46 | Current combined network/data CDK candidate based on 50ac0cf; keep EKS/task 0.5, Cognito app-client, Route53/ACM/domain and F9.6 outside scope. |
| I2 even | F5.4 | #45 | Latest fresh-master F5.4 candidate; #38 is source/history reference only. Continue #45, preserve generate() compatibility, SSE success/error terminal semantics, cancellation, quota and tenant cache isolation. |
| I2 even | F3.4 | #18 | Reapply only manifest worker/test paths onto current shared F2.1 contract; keep document-version FK and manifest-before-INDEXED. |
| I2 even | F2.2 | #25 | Reapply ACL worker/Pinecone/test paths; use event-type-specific outbox and shared DB lease/fencing; reconcile latest ACL, no process-local lock as distributed guard. |
| I2 even | F2.4 | #23 | Reapply coordinator/test paths; consume shared DocumentRepository and durable F3.4 manifest; no private repository. |
| I2 even | F7.2 | existing capability registry | Concrete backend remains absent; map only documented typed endpoints, verified tenant context and per-resource ACL. Do not invent routes. |

I1 next: (1) refresh/review F2.1 #42 on latest master, correcting the stale 27-method note to 28 where appropriate; (2) implement QA-0018 provider-specific Cognito scope mapping in #44 without changing canonical assertions; (3) continue #46 CDK source with explicit gates. I2 next: (1) continue #45 only for F5.4; (2) reapply F3.4; (3) F2.2; (4) F2.4; (5) F7.2 typed backend after approved route/DTO mapping. Do not work on duplicate F5.4 PR #38 as a second integration target.

Current master used as the base recorded by the latest PR #44/#45/#46 descriptions: `50ac0cf7323244612daddb29f892f177d4e8aa58`. PR #42 still records older base `d71aa0f854b0ba046a4e26db745131145c1e4406`; I1 must re-check exact branch compare and refresh before integration. These are source-level handoffs, not mergeability or validation claims.

All tests, lint, type-check, builds, migrations, CI, CDK/Helm validation, deployments and cloud operations remain **NOT RUN / DEFERRED**. No PR merged, no force-push, no workflow or automation schedule changed.

Danh sách candidate hiện tại (22/12/2026 17:01 +07:00): I1 tiếp tục #42 (F2.1/F2.3), #44 (F1.3/F7.3 + F11.1) và #46 (F9.1/F9.2); I2 chỉ tiếp tục #45 cho F5.4, sau đó reapply F3.4 #18, F2.2 #25, F2.4 #23 và triển khai F7.2 theo contract đã duyệt. #38 chỉ là source/reference, không phải target song song. #42 cần refresh vì base ghi nhận cũ hơn master dùng bởi #44/#45/#46. Tất cả validation vẫn NOT RUN / DEFERRED; không merge, force-push hoặc thay đổi lịch/workflow.


## SA decisions and live coordination — 2026-12-22 18:07 +07:00

- Latest master inspected before this update: `5f150d5bc15acf11fab6f8d4fef99bb29befa985`. Current fresh-master candidate PRs: #51 F2.1/F2.3 (20 ahead/0 behind), #52 F1.3/F7.3/F11.1 (compare to be refreshed after SA docs), #53 F9.1/F9.2 (based on current master), #47 F5.4 (24 ahead/0 behind). PR #45 is superseded by #47; PR #46 is superseded by #53; PR #44/#42 are stale source references, not integration targets. PR #48 is an I2 escalation asking for F3.4 repository boundary; SA resolves it in QA-0020.
- **F3.4 boundary decided (QA-0020):** choose option A. I1 extracts the one PostgreSQL DocumentRepository implementation into reusable workspace package `packages/rag-storage`; `rag-storage` depends only on `rag-contracts` and psycopg and contains no service app/business wiring. I1 owns root workspace, package, and doc-service wiring. I2 owns ingest-worker dependency/wiring and manifest processor/tests, consuming the same adapter. No worker→doc-service package import, no internal HTTP API, no second SQL repository. Preserve all 28 port methods, tenant-local RLS, outbox/lease semantics and transaction behavior. I2 can continue deterministic manifest/DTO/test source while I1 publishes the package; production persistence wiring follows the explicit package handoff.
- **F7.3 Cognito M2M audience blocker decided (QA-0021/ISSUE-0013):** AWS documentation states RFC 8707 resource binding cannot be requested with Cognito client-credentials M2M. Keep Cognito as inbound user issuer candidate only. Use a separate resource-capable generic OIDC/Keycloak-compatible issuer for MCP→query-api service Client Credentials; retain exact query-api `aud`, exact issuer, allowed client actor and canonical `rag:query` checks. Keep the RS256 delegated user assertion as the second independent credential. QA-0018 Cognito scope mapper applies only at inbound Cognito user-token boundary, not to service M2M verifier. I1 owns separate issuer/JWKS settings and tests; I2 only consumes shared auth client/header port. Task 0.3 operator confirmation remains for real issuer/client/audience configuration, not source design.
- **I1 odd queue:** (1) PR #51 F2.1/F2.3 fresh-master source review and shared adapter extraction into `rag-storage`; preserve 28 methods and all RLS/transaction/outbox/deletion guards; (2) PR #52 F1.3/F7.3/F11.1 update per QA-0021, keep Cognito inbound mapper, move service M2M to separate resource-capable issuer; (3) PR #53 F9.1/F9.2 network/data CDK source, keep EKS/task 0.5, Cognito provisioning, Route53/ACM and F9.6 outside scope. I1 also owns MCP main.py auth+audit host integration; do not overwrite either wrapper.
- **I2 even queue:** (1) PR #47 F5.4 is sole streaming integration target; PR #45 superseded. Preserve generate() compatibility, typed delta/final events, incremental semantic and analytical answer streaming, cancellation, no done on error, quota and tenant/principal/ACL/index cache identity. (2) F3.4: implement deterministic manifest and worker against `rag-storage` after I1 handoff; persist after vector upsert and before INDEXED, version FK and exact prior-manifest cleanup. (3) F2.2 ACL worker using shared outbox event type + DB lease/fencing and latest ACL reconciliation; (4) F2.4 deletion coordinator on shared port/manifest; (5) F7.2 concrete MCP backend using I1 auth port. Independent hardening PR #49 (CSV null semantics) and #50 (PostgreSQL sequence-mutating SELECT guard) may proceed in parallel without changing the primary queue or shared F2.1/auth files. PR #48 is documentation-only escalation and is superseded by QA-0020 decision.
- PR #51 source description reports 28/28 port/adapter methods, event-type-filtered outbox, persistent monotonic ACL lease fencing counter, authorization recheck on deletion replay, guarded RETRYABLE/DELETED transitions, transaction-local tenant RLS and SQS publish after commit. Source review/acceptance remains in progress; no runtime claim.
- PR #52 reports auth/audit source and Cognito scope mapper but explicitly notes the Cognito M2M audience incompatibility. Apply QA-0021 before considering auth source ready. F7.3 remains end-to-end incomplete until I2 F7.2 consumes the downstream auth port.
- PR #53 reports isolated VPC/data CDK resources and authored assertion tests. EKS, Cognito app-client, Route53/ACM/domain and observability remain excluded/gated.
- All tests, migrations, lint/type/build, CI, CDK/Helm validation, deployments and cloud operations remain **NOT RUN / DEFERRED**. No PR merged, no force-push, no workflow or schedule changed.


## Final branch freshness after QA-0020/QA-0021 — 2026-12-22 18:07 +07:00

Master after SA docs/comments: `9b7f988c2ac343395e457ff5a31bf9cf3e9929e5`. Exact GitHub compare against master:

| PR | Workstream | Ahead / Behind | Current decision |
|---|---|---:|---|
| #51 | I1 F2.1/F2.3 | 20 / 7 | Sole fresh-master F2.1 candidate; I1 adds QA-0020 `rag-storage` extraction and refreshes safely after SA docs. |
| #52 | I1 F1.3/F7.3/F11.1 | 42 / 7 | Sole auth/audit candidate; apply QA-0021, separate Cognito inbound user issuer from resource-capable service M2M issuer. PR body currently adds a file named ISSUE-0011 for Cognito M2M, colliding with master ISSUE-0011 deletion cascade; replace with ISSUE-0013 and do not import stale issue number. |
| #53 | I1 F9.1/F9.2 | 11 / 7 | Current infra candidate; rebase/reapply only infra-owned paths as needed; EKS/task 0.5, Cognito provisioning, DNS/ACM and F9.6 remain excluded. |
| #47 | I2 F5.4 | 24 / 7 | Sole F5.4 candidate; #45 superseded. Continue source review and keep all provider/query/cache/test paths isolated from I1. |
| #48 | I2 F3.4 QA escalation | 4 / 7 | Resolved by QA-0020 option A; documentation-only branch is not an integration target. |
| #49 | I2 F4.3 hardening | 3 / 7 | Independent CSV string/null semantics fix; may continue as a separate narrow PR. |
| #50 | I2 F6.3 hardening | 2 / 7 | Independent SQL AST sequence-side-effect guard; may continue separately. |

Seven behind commits are SA documentation updates after the common base; they do not establish source conflicts. Refresh safely and preserve master QA/issue/ledger. No PR was merged or force-pushed.


Final compare after the last ISSUE-0005/ISSUE-0010 SA commits: master `58eedd933c5a5adad8b22fe3d1943674454d0bca`; PR #51 = 20/10, #52 = 42/10, #53 = 11/10, #47 = 24/10, #49 = 3/10, #50 = 2/10 (ahead/behind). The ten behind commits are SA documentation-only commits after their common base. Refresh/reapply source-only paths safely; this is not evidence of source conflict. QA-0020 and QA-0021 remain the binding decisions. No PR merged or force-pushed.


## SA live coordination — workload-based ownership (2026-12-22 19:03 +07:00)

**Binding rule / Quy tắc bắt buộc:** There is no odd/even task-ID ownership. SA assigns and rebalances tasks based on workload, dependencies, expertise, risk, capacity and non-overlapping file ownership. Historical odd/even wording above is historical only and is superseded by QA-0022.

- Latest master before this ledger append: `7f4941cf862f9695faa8af5090098eb433c50669`.
- PR #55 is I1's current F2.1/F2.3 source candidate (13 ahead / 0 behind). It publishes `packages/rag-storage` and `rag_storage.PostgresDocumentRepository.from_dsn(dsn)`; I1 must finish the 28-method, RLS, transaction, outbox, lease, deletion and production-injection source review. No runtime validation is implied.
- PR #54 is I2's F3.4 DTO/processor source slice (7 ahead / 0 behind). Package handoff from #55 is now available. I2 must reapply only DTO/processor/test paths onto a branch based on #55 head `b76719ed75` (or later handed-off head), add ingest-worker dependency/wiring, persist after vector upsert and before INDEXED, and clean old vectors using exact prior-manifest IDs. Drop #54's stale task-ledger edit. No duplicate SQL or repository abstraction.
- PR #47 is I2's sole F5.4 candidate (24 ahead / 11 behind). Continue source-only streaming/cache work and preserve `generate()`; reapply only query/provider/cache/test paths while preserving master docs.
- PR #52 is I1's auth/observability candidate (42 ahead / 11 behind). Apply QA-0021's separate inbound Cognito and downstream resource-capable M2M issuer model. Remove stale PR-added ISSUE-0011 file/reference and use master ISSUE-0013; preserve dual credentials and OTel audit wrapper. F7.3 remains incomplete until F7.2 consumes the auth port.
- PR #53 is I1's isolated F9.1/F9.2 candidate (11 ahead / 11 behind). Continue source only; EKS/task 0.5, Cognito app-client, Route53/ACM/domain and F9.6 remain gated/out of scope.
- I2 may continue independent narrow PR #49 (F4.3 CSV string/null semantics) and #50 (F6.3 PostgreSQL sequence side-effect guard) without overlapping primary streams.
- Next dependency queue: #55 shared adapter → #54 F3.4 durable manifest → F2.2 ACL worker and F2.4 deletion coordinator. F2.2 uses event-type-specific outbox + DB lease/fencing; F2.4 uses the shared repository and durable manifest. F7.2 backend follows shared I1 auth port and owns only MCP capability/backend paths.
- All tests, lint, type-check, builds, migrations, CI, Helm/CDK validation, deployment and cloud operations remain **NOT RUN / DEFERRED**. No PR merged/force-pushed; no schedule or workflow changed.



## SA live decision — F3.4 shared manifest and lifecycle blockers (2026-12-22 20:06 +07:00)

QA-0025 resolves the explicit I2 escalations QA-0023 and QA-0024. There is no odd/even task ownership; assignments below are workload/dependency based.

- **I1 / PR #55 — priority shared-contract extension:** add immutable `ChunkManifestRecord`, `list_chunk_manifests(tenant_id, doc_id)`, and atomic `complete_ingest(tenant_id, doc_id, event_id, doc_version_hash, index_version, chunk_ids)` with typed idempotent result. Own only shared contracts, adapter, package exports and their tests. `complete_ingest` atomically verifies exact event/version/job, persists manifest, and transitions document + version + job to INDEXED under tenant RLS. Reject deletion/mismatch/conflicting replay. INDEXED is the terminal success value from the existing IngestStatus enum.
- **I2 / PR #56 — worker-only integration:** keep current safe partial behavior until I1 publishes the APIs; then consume both methods, clean exact IDs from prior document versions for the same index only, retain old-index manifests/vectors for blue-green rollback, and ack SQS last. Own ingest-worker wiring/processor/tests only; do not modify shared port/adapter/migration.
- **I2 independent streams:** continue #59 F5.4 as primary independent work; #58 F4.3 and #57 F6.3 remain isolated narrow hardening. Avoid starting F2.2/F2.4 worker integration until shared APIs are published; prepare source/test plans only.
- **I1 secondary:** #52 auth/observability and #53 infra continue in their existing isolated paths after the #55 shared contract is published. #52 must consume QA-0021 and remove ISSUE-0011 collision; F7.3 remains incomplete until I2 F7.2 consumes the auth port.
- PR #55 head at review: `eefc3a30cb9a90411a49aedaeaf92b797933d01e`; PR #56 head: `47745bd38d2b1d9b12a76b2f53b7216cf274f4f9`. PR #56 is stacked on #55. Do not retarget/merge until dependency integration is authorized. I1 should post exact API signatures and handoff on #55; I2 should reapply worker-only paths on the updated #55 base after that handoff.
- QA-0023/0024 are resolved by QA-0025; ISSUE-0014/0015 now record implementation status. No broad vector filter deletion; no duplicate repository; external vector operations stay outside DB transaction.
- All tests, lint, type-check, builds, migrations, CI, Helm/CDK validation, deployment and cloud operations remain **NOT RUN / DEFERRED**. No PR merged/force-pushed; no schedules/workflows changed.


## SA live reconciliation — post-QA-0025 source handoff (2026-12-22 21:04 +07:00)

**Observed master / Master đã kiểm tra:** `bf73c4ddb42d5253fe2cec3f9e9f2e39fe86ddb5`. This head includes an accidentally committed contract-test file `tests/contracts/test_chunk_manifest_repository_contract.py`; recovery PR #60 removes only that file. Keep #60 Draft/unmerged until reviewed; do not create further direct-to-master source commits. / HEAD này có một file contract test bị commit nhầm; PR #60 chỉ xóa file đó. Giữ Draft/chưa merge cho tới khi review.

**F3.4 dependency has advanced:** I1 has now published the QA-0025 shared APIs on PR #55 at head `04d13c44a33e326ca9fc1010d1da084999626465`: immutable `ChunkManifestRecord`, `IngestCompletionResult`, tenant-scoped `list_chunk_manifests(tenant_id, doc_id)`, and transactional `complete_ingest(...)`; migration 004 binds ingest jobs to document versions. The implementation and authored unit/contract/PostgreSQL test sources are on #55. This is a source handoff only; no validation has run.

**Current assignment / Phân công hiện tại (workload-based; no parity rule):**

| Owner | Priority | PR/task | Next action and acceptance |
|---|---:|---|---|
| I1 | P0 | #55 F2.1/F2.3 + F3.4 shared contract | Keep sole ownership of `rag-contracts`, `rag-storage`, migrations and doc-service. Source-review the new API transaction/replay/deletion guards and all repository methods; address review findings on #55 only. No ingest-worker edits. |
| I2 | P0 | #56 F3.4 worker | Reapply only `services/ingest-worker/**` and its owned tests onto the exact updated #55 head above (or later explicitly handed-off head). Require job `doc_version_hash` and `index_version` before vector upsert; use those values for metadata/manifest; then vector upsert → `complete_ingest` → exact-ID deletion from older manifests for same index only → SQS ack last. Preserve old-index manifests/vectors; retries after completion/cleanup failure must be safe. Drop stale QA-0023/0024 and shared package/adapter/migration snapshots. Update #56 base to #55 after safe reapplication; do not merge/retarget to master without authorization. |
| I2 | P1 | #59 F5.4 | Continue independent streaming/cache source and tests; preserve `generate()`, tenant/principal/ACL/index cache isolation, ordered SSE, upstream cancellation and no false done on error. Do not edit shared document repository or ingest-worker paths while refreshing #56. |
| I2 | P2 | #58 F4.3; #57 F6.3 | Keep narrow isolated hardening PRs; no shared auth/storage/worker files. |
| I1 | P1 | #52 auth/OTel; #53 infra | Continue isolated source-only work after #55 review checkpoint. #52 must keep separate inbound Cognito and downstream resource-capable M2M issuers per QA-0021 and avoid ISSUE-0011 filename collision (use ISSUE-0013). F7.3 is not end-to-end until I2 F7.2 consumes the auth port. #53 retains EKS/task 0.5 and operator-owned DNS/ACM gates. |
| SA | P0 | #60 recovery | Review the one-file removal against master and feature branch; no source rollback. Keep Draft until safe cleanup is confirmed. |

**Dependency order / Thứ tự phụ thuộc:** #55 shared contract (now published; source review ongoing) → #56 worker-only reapplication/integration → F2.2 ACL worker and F2.4 deletion coordinator using the same shared port/manifest. I2 may continue #59 independently while #56 is being reconciled, but must not create overlapping edits. After #56 handoff, I2 proceeds F2.2 before F2.4 because deletion depends on durable manifest cleanup. F7.2 follows I1's auth port and must use documented typed backend routes only.

**Branch freshness / Độ mới branch:** compared against current master, #55 is 33 ahead / 7 behind, #56 is 30 ahead / 7 behind and still stacked on an older #55 base, #59 is 17 ahead / 5 behind, and #60 is 1 ahead / 0 behind. These counts indicate divergence/freshness, not proof of source conflicts. The seven behind commits include master documentation and the accidental test file. Inspect exact changed paths before any reapplication; never overwrite concurrent source. #55 source files are separate from #59 query/provider paths. #56 must be rebuilt from worker-owned paths only.

**Execution guardrail:** no runtime environment. Tests, lint, type-check, builds, migrations, CI, Helm/CDK validation, deployments and cloud operations remain **NOT RUN / DEFERRED**. No PR merge/force-push; no schedule/workflow changes. Historical odd/even statements in older ledger sections are superseded by QA-0022 and this workload-based assignment.

## Live coordination checkpoint — 2026-12-22 22:06 +07

This checkpoint supersedes stale ownership and branch snapshots in earlier ledger sections where they conflict. No task is allocated by odd/even ID.

| Owner | Priority | Active PR / task | File boundary and acceptance |
|---|---:|---|---|
| I1 | P0 | [#55 F2.1/F2.3 shared storage](https://github.com/phanthienquoc/chat-template/pull/55) | Own shared contracts, rag-storage, migrations, Settings and doc-service wiring. Current head 76eb619f8325fba962e180e522d1e4282d3f9011; finish QA-0025 API review and add only typed acl_sync_tenant_ids Settings field per QA-0026. Preserve all 28 repository methods, transaction-local RLS, event-type outbox, ACL lease/fencing, deletion guards and production injection. Refresh stale docs from latest master without replacing source. |
| I2 | P0 | [#61 F3.4 worker](https://github.com/phanthienquoc/chat-template/pull/61) | Own only ingest-worker source/tests. Current head e53bea999bc2b172f16f671848df955f7cca43c3, based on earlier #55 handoff 04d13c44a33e326ca9fc1010d1da084999626465. Refresh onto current #55 head 76eb619f8325fba962e180e522d1e4282d3f9011; keep atomic complete_ingest, exact old-version/same-index cleanup, old-index retention and ACK-last. No shared port/migration/doc-service edits. |
| I2 | P0 after #61 refresh | [#62 F2.2 ACL sync](https://github.com/phanthienquoc/chat-template/pull/62) | Own ACL processor, Pinecone updater, consumer and tests. Implement QA-0026 config-backed TenantIdSource using the shared setting; wire ACL poller as a separate lifecycle from ingest SQS. Keep tenant-scoped event claim, owner/fencing/revision checks, exact manifest IDs and no ACK on failure. Base on refreshed #61; no shared Settings edits or global SQL. |
| I2 | P1 independent | [#59 F5.4 streaming/cache](https://github.com/phanthienquoc/chat-template/pull/59) | Continue query/provider/cache/test paths only. Preserve generate(), true incremental SSE, cancellation, quota behavior and tenant/principal/ACL/index cache isolation. |
| I1 | P1 | [#52 F1.3/F7.3/F11.1](https://github.com/phanthienquoc/chat-template/pull/52) | Auth/OTel source only. Preserve separate Cognito inbound user and resource-bound service issuer/JWKS; delegated RS256 assertion and audit behavior. Resolve stale issue references against ISSUE-0013; do not touch I2 MCP backend. |
| I1 | P2 | [#53 F9.1/F9.2](https://github.com/phanthienquoc/chat-template/pull/53) | CDK network/data source only; keep EKS and operator-owned DNS/ACM/Cognito provisioning gated. QA-0028/ISSUE-0018 role mismatch requires separate contract decision before claiming database stack source complete. |
| I2 | P2 | [#58 F4.3](https://github.com/phanthienquoc/chat-template/pull/58), [#57 F6.3](https://github.com/phanthienquoc/chat-template/pull/57) | Continue narrow CSV null and SQL sequence hardening in isolated paths; do not overlap #59 or #62. |

### Dependency and rebase rules

- #55 shared contract/adapter → #61 F3.4 worker → #62 F2.2 ACL consumer. #61 and #62 are stacked and must be refreshed in that order after #55 advances; compare exact refs and preserve each owner's paths. Do not force-push or overwrite concurrent commits.
- F3.4 manifest + F2.1 repository/outbox → F2.2 and F2.4. F2.2 remains incomplete until trusted tenant source is wired and ACL consumer composition exists.
- I1 downstream auth port → I2 F7.2 concrete MCP backend; F7.3 is not end-to-end complete until the backend consumes it.
- Source implementation and authored tests continue without a runtime. All execution-dependent checks remain NOT RUN / DEFERRED.

### SA review findings

- Master HEAD at this checkpoint: 9ed413dfd89a80126c2c198711a69b6e097eadc8.
- Master ledger opening paragraph and ADR-0001 §2 retained obsolete parity ownership language; this checkpoint replaces that rule with QA-0022 workload-based allocation.
- PR #55 advanced after the #61 base handoff. GitHub compare reports #55 current head vs #61 head as diverged 4/4; changed paths are disjoint (shared package/contract/migration vs seven ingest-worker paths), but I2 must refresh and inspect rather than assume conflict-free.
- PR #62 escalation is resolved by QA-0026: deployment-provided ACL_SYNC_TENANT_IDS, process-start snapshot, fail closed when empty/invalid, restart/rollout required for tenant changes. No global tenant query.
- PR #59 is an independent current F5.4 stream and should continue while the F3.4/F2.2 stack is refreshed.


## SA live decisions — QA-0027 / QA-0028 (2026-12-22 23:01 +07)

This checkpoint supersedes earlier unresolved escalations for these two topics. Ownership remains workload-based; no odd/even allocation.

### QA-0027 — worker instrumentation boundary
- **I2 owns final composition** of `services/ingest-worker/rag_ingest_worker/worker.py` and `tests/unit/test_ingest_worker.py` for F3.4/F2.2.
- **I1 owns F11.1 helper only**, outside those two files. Extract SQS/OpenTelemetry propagation into an isolated reusable helper with its own tests; remove direct worker.py/test_ingest_worker.py edits from #52 after preserving behavior.
- I2 integrates the helper on #63/#64. Acceptance: trace propagation retained, instrumentation cannot change ack/retry semantics, F3.4 ACK-last and F2.2 independent ACL lifecycle unchanged.
- QA-0027 and ISSUE-0017 are the authoritative bilingual decision.

### QA-0028 — canonical PostgreSQL role
- Canonical MVP write-capable application login: `rag` across Compose, CDK generated RDS username and migrations.
- `rag_readonly` remains NOLOGIN/query-only. FORCE RLS and transaction-local `app.tenant_id` remain mandatory; never grant BYPASSRLS.
- I1 changes PR #53 CDK generated username `rag_app` → `rag`; I1 audits migration grants in #55 (001–004) and verifies app secret references. Generated RDS credential is the app login in this MVP; separate bootstrap/runtime credentials are future hardening.
- Acceptance: source-level role names/grants align; no migration execution/CDK synth/runtime validation. QA-0028 and ISSUE-0018 are authoritative.

### Current queue and dependency-aware ownership
- **I1 P0:** #55 shared storage + QA-0026 typed `acl_sync_tenant_ids` field + QA-0028 migration grant audit. Keep ownership of contracts, storage, migrations, Settings, doc-service.
- **I1 P1:** #53 CDK role alignment; #52 isolated F11.1 helper/auth work. #52 must remove both I2-owned worker paths after extracting helper.
- **I2 P0:** #63 F3.4 worker final composition; #64 F2.2 tenant allowlist/ACL consumer stacked on #63. I2 owns ingest-worker worker/tests, ACL worker files and their tests only. #64 remains blocked on the typed Settings field from #55.
- **I2 P1:** #59 F5.4 streaming/cache independently; #58 F4.3 and #57 F6.3 remain isolated and may progress if capacity allows.
- After #64 Settings handoff, I2 proceeds to F2.4 deletion coordinator using shared repository and durable manifest; F7.2 MCP backend follows I1 auth port and is required before F7.3 is called end-to-end.
- No tests/build/lint/typecheck/CI/migrations/CDK/Helm/runtime/cloud operations. All validation NOT RUN / DEFERRED. No merge, force-push, workflow or schedule changes.


## SA live reconciliation — 2026-12-23 00:01 +07

This section supersedes earlier task snapshots above. Current master was inspected at `bf2dd73a38ef43cd3fdf3b3ad9ae69d46cb101d8`. The open-PR inventory was fetched from GitHub; all candidate PRs below remain Draft/unmerged.

### Verified branch state

| PR | Current head | Base | Current finding |
|---|---|---|---|
| #55 shared storage | `754ae7a0c2801d11f9e2cc39c9cc6cdb4fa09401` | master at `7f4941cf862f9695faa8af5090098eb433c50669` | 38 commits, 20 changed paths; includes QA-0026 typed Settings field and QA-0028 role/grant audit, but base is stale (32 behind latest master). |
| #63 F3.4 worker | `b59051b223fde238ab701e73644d06208ef28847` | #55 at `76eb619f8325fba962e180e522d1e4282d3f9011` | 7 worker-owned paths; based on old #55 head, must refresh after #55. |
| #64 F2.2 ACL | `5e0ef8599bfab86d67438ed1a2a1dcf25e5cfded` | #63 at `b59051b223fde238ab701e73644d06208ef28847` | 8 ACL/Pinecone paths; logger NameError fixed; stacked on #63 and must refresh after #63. |
| #59 F5.4 | `4379610fc6733dd5857515c5a6ede702266b28fb` | master at `ceb255bc3de44ade6d85a77ba99525d9992d34f0` | 17 paths; GitHub reports mergeable=false, stale base; independent source stream. |
| #52 Auth/OTel | `7bac2fa141c3766a68b136ed362947138f2de36a` | master at `5f150d5bc15acf11fab6f8d4fef99bb29befa985` | 32 paths; mergeable=false; still directly edits I2-owned worker.py and test_ingest_worker.py despite QA-0027. |
| #53 Infra | `390fc04a95bbc14b723cd3eb2456ea8f49f966a0` | master at `5f150d5bc15acf11fab6f8d4fef99bb29befa985` | 12 paths; mergeable=false; contains stale QA/issue snapshots; role source now aligned to `rag`, but needs source-only refresh. |
| #58 F4.3 | `6e9bf71a3b4163d2fb958ae27c053b950522d6e5` | master at `ceb255bc3de44ade6d85a77ba99525d9992d34f0` | 2 paths; mergeable=false; independent CSV null-semantics hardening. |
| #57 F6.3 | `175e841ebbd2e87e1e73f53de597e8c21c7163a2` | master at `ceb255bc3de44ade6d85a77ba99525d9992d34f0` | 2 paths; mergeable=false; independent SQL sequence side-effect guard. |

### Decisions and ownership now authoritative

- QA-0026 is implemented on #55: `Settings.acl_sync_tenant_ids` typed list with empty default; I1 comment at 15:55Z confirms. #64 remains stacked pending refresh to this Settings handoff.
- QA-0027 is DECIDED on master: I2 exclusively owns `services/ingest-worker/rag_ingest_worker/worker.py` and `tests/unit/test_ingest_worker.py`. I1 must extract SQS/OTel propagation into a reusable helper outside those paths, add helper-specific tests, and remove direct edits to both paths from #52. I2 integrates helper while preserving F3.4 ACK-last and F2.2 independent poller behavior.
- QA-0028 is DECIDED on master: canonical MVP login `rag`; CDK now uses generated secret username `rag`, migrations 001–004 were audited on #55, `rag_readonly` remains NOLOGIN/query-only, FORCE RLS and transaction-local tenant context remain mandatory, no BYPASSRLS. I1 has published both source updates on #53/#55.
- Do not create duplicate QA records for these decisions. Update only the existing ledger and PR handoffs.

### Rebalanced queue

1. **I1 P0 — #55 refresh/reconciliation:** reapply the 20 owned shared contract/storage/migration/Settings/doc-service paths onto latest master `bf2dd73a`; preserve latest master docs/ledger and all unrelated source. Re-check all 28 repository methods, RLS, event-scoped outbox, legacy replay guard, QA-0025 manifest completion, QA-0026 Settings and QA-0028 grants. Publish exact new head and source-only diff summary. No merge.
2. **I2 P0 — #63 then #64 refresh:** after #55 publishes a new head, refresh #63's seven ingest-worker paths onto that exact head; then refresh #64's ACL/Pinecone paths on top. I2 retains worker.py/test_ingest_worker.py final ownership and verifies typed Settings integration. Never reapply whole-file snapshots without diff inspection.
3. **I1 P1 — #52 helper extraction:** do this in parallel with #55 only in non-overlapping helper/auth/MCP/query-api paths. Remove worker.py and test_ingest_worker.py from #52; no I1 edits to I2-owned worker composition. F7.3 remains not end-to-end until I2's concrete F7.2 backend consumes both credentials.
4. **I2 P1 — #59 refresh:** independently reapply its 17 F5.4 paths onto latest master; preserve additive streaming port, generate() compatibility, SSE terminal semantics, cancellation, quota and tenant/principal/ACL/index cache identity. This is the parallel task while #63 waits on #55.
5. **I1 P2 — #53 refresh:** reapply only infra source/config/test paths onto latest master, preserve QA-0028 decision without branch-local stale docs. Keep EKS, Cognito provisioning, Route53/ACM and F9.6 out of scope.
6. **I2 P2 — #58/#57:** may continue independently after #59 source refresh if capacity allows; do not combine their unrelated files.
7. **I2 next after #64:** F2.4 deletion coordinator consumes shared repository and durable manifest; preserve exact-ID deletion, idempotent step progress and DELETING/DELETED guard. F7.2 concrete MCP backend remains a separate dependency-ready task after auth port contract; it is required for F7.3 end-to-end.

### Acceptance and validation

- Source acceptance is not runtime acceptance. PRs remain Draft until review and explicit merge authorization.
- No unit/integration tests, lint, type-check, builds, CI, migrations, CDK/Helm validation, deployment, cloud operation or runtime validation were run. All remain **NOT RUN / DEFERRED**.
- No workflow or automation schedule changes; no force-push, merge or overwrite of concurrent work.


## SA live reconciliation — 2026-12-23 03:10 +07

This checkpoint supersedes the 01:09 snapshot where refs/ownership have changed. Latest master inspected: `9ece3beca300fafc9ece4960657c47f57ae15927`. All ownership remains workload/dependency based; no odd/even task rule.

### Verified live PR state

| PR | Current head / base | Status | SA finding |
|---|---|---|---|
| #55 shared storage | `754ae7a0c2801d11f9e2cc39c9cc6cdb4fa09401` / master `7f4941c` | Draft, 38 commits, 20 files, mergeable=true | Contains typed `acl_sync_tenant_ids` and QA-0028 role/grant audit. Still 32 commits behind current master; source-only refresh required. |
| #63 F3.4 | branch `feat/rag-mvp-f3-4-worker-current-storage-refresh` / #55 old head | Draft, 7 files | Wait for refreshed #55; reapply only seven worker-owned paths. |
| #64 F2.2 | branch `feat/rag-mvp-f2-2-acl-sync-tenant-allowlist-refresh` / #63 old head | Draft, 8 files, 13 commits | Settings dependency is source-resolved; refresh after #63. Preserve logger fix and ACL lifecycle. |
| #66 F5.4 | `6302359c21a99d9cf47062c426ce9a47e77a869a` / master `9ece3be` | Draft, 17 files, mergeable=true | Fresh-master candidate supersedes stale #59 for current review. Source review pending; no runtime acceptance. |
| #52 auth/OTel | branch `feat/rag-mvp-implementer-1-auth-observability-refresh-20261222` / old master | Draft, 32 files, mergeable=false | Still contains I2-owned worker.py and test_ingest_worker.py; QA-0027 not yet implemented in source. |
| #53 infra | branch `feat/rag-mvp-implementer-1-infra-refresh-20261222` / old master | Draft, 12 files, mergeable=false | QA-0028 source alignment is present; still needs infra-only fresh-master refresh. |

### Rebalanced assignments and exact handoffs

1. **I1 P0 — #55:** create a fresh-master source-only branch/reapplication of the 20 shared-storage/contract/migration/Settings/doc-service paths. Preserve all current master docs/ledger and unrelated source. Re-review 28-method parity, QA-0025 atomic completion/manifest enumeration, legacy outbox replay/claim guard, tenant-local FORCE RLS, event-type claims, ACL lease/fencing, and canonical `rag` grants. Do not touch I2 worker paths. Publish new head and exact path list.
2. **I1 P1 — #52:** extract SQS/W3C OTel propagation into an I1-owned reusable helper outside worker.py/test_ingest_worker.py, author helper tests, then remove both I2-owned paths from #52. Helper must not own scheduling, retry, ACK or business ordering. Refresh I1-owned auth/helper paths onto current master after removing overlap.
3. **I2 P0 after #55 — #63 then #64:** refresh seven F3.4 worker paths onto exact new #55 head, then refresh ACL/Pinecone-only #64 on top of new #63. I2 remains sole owner of worker.py/test_ingest_worker.py. Preserve upsert → complete_ingest → exact prior-version/same-index cleanup → ACK-last, old-index retention, typed allowlist fail-closed, independent ACL poller, tenant/event-scoped claims, fencing/revision rechecks and no ACK on failed sync. Integrate I1 helper only after API/path handoff.
4. **I2 P1 — #66:** source-review F5.4 provider stream terminal/error handling, cancellation/close (especially Bedrock iterator), SSE exactly-one-done, completed-stream-only cache writes, lazy quota, and tenant/principal/ACL epoch/active-index cache identity. Keep tests NOT RUN / DEFERRED.
5. **I2 P1 next independent implementation — F2.4:** start a separate branch against the published DocumentRepository port, without editing shared adapter/migrations/doc-service. Use trusted DeletionContext and exact manifest IDs; authorize before DELETING; bind idempotency to tenant+doc; persist retry-safe vectors → atomic CSV cleanup → object storage → DELETED progress; preserve ACL epoch invalidation and fail closed on missing context. If a required API is absent, create/update bilingual QA and continue another independent task; do not duplicate SQL.
6. **I1 P2 — #53:** refresh only infra source/config/test paths onto current master, retain `rag` username assertion, exclude branch-local stale QA/issue docs, EKS, Cognito provisioning, Route53/ACM and F9.6.

### Validation and integration gates

- #55 → #63 → #64 remains the required dependency order. No PR is authorized to merge by this checkpoint.
- #52 must remove the worker overlap before source review; #53 needs source-only refresh; #66 needs source review.
- Unit/integration tests, lint, type-check, builds, CI, migrations, CDK/Helm validation, deployments, cloud operations and runtime remain **NOT RUN / DEFERRED**. Do not make them prerequisites for continued source implementation.
- No force-push, whole-file overwrite, workflow changes or schedule changes.


## SA live reconciliation — 2026-12-23 04:05 +07

Latest master inspected: `758c2c7922ed5e8bf7c3dc0e18464c20061f971e`. Re-read current task ledger, all master QAs, all issues, ADR-0001 and live PRs/implementer handoffs. Ownership remains workload/dependency based; there is no odd/even rule.

### Verified changes since the 03:10 checkpoint

| PR | Current status | SA finding |
|---|---|---|
| #69 | Draft, fresh-master auth/observability | QA-0027 source ownership is now addressed: 28 I1-owned paths, no worker.py/test_ingest_worker.py, new `rag_core.sqs_tracing.sqs_consumer_span` helper and helper tests. I2 owns integration into final worker composition. |
| #70 | Draft, fresh-master F9.1/F9.2 | Ten infra-only paths, preserves canonical `rag` RDS username and assertion, excludes stale QA/issue/ledger snapshots and out-of-scope EKS/Cognito/Route53/ACM/F9.6. |
| #55 | Draft, 38 commits, 20 paths | Still the P0 dependency. It has Settings field and migration role audit, but is not refreshed to current master. Must source-reapply its owned paths onto 758c2c7 before #63/#64 refresh. |
| #63 / #64 | Draft, stacked on stale #55/#63 refs | Keep unchanged until #55 fresh-master handoff. Then I2 refreshes #63 and #64 in order, preserving helper integration and ACL logger fix. |
| #66 | Draft, 17 F5.4 paths, fresh-master branch | Independent stream. Source review found a Bedrock cancellation race; decision recorded in QA-0029 / ISSUE-0019 below. |
| #52 / #53 / #59 | Historical candidates | Superseded by #69, #70 and #66 respectively; do not continue these stale PRs. |

### Decisive blocker resolution — F5.4 Bedrock cancellation

QA-0029 decides a single-owner blocking iterator pump for Bedrock: exactly one worker thread may call `next(iterator)`; on consumer cancellation, request transport interruption by invoking the stream's `close()` exactly once, then await/shield the in-flight read thread to terminate before returning cancellation. Never start a second iterator read or a second close concurrently; suppress cleanup exceptions only while preserving the original cancellation. Normal exhaustion must close once and emit exactly one `LlmStreamFinal` only after `messageStop`; provider errors and cancellation emit no final event. Add deterministic blocking-iterator tests proving close unblocks the read, no concurrent next/close duplication, and cancellation propagates without leaking the worker. If the SDK stream close cannot interrupt a blocked read in a supported botocore transport, use an explicit finite read timeout and document bounded cancellation rather than detaching a thread. No runtime test is run now.

### Rebalanced explicit queue

1. **I1 P0 — PR #55:** create fresh-master source-only reapplication of the 20 shared-storage/contract/migration/Settings/doc-service paths onto master 758c2c7. Preserve current master docs/ledger/QAs/issues. Re-review 28-method parity, transaction-local FORCE RLS, event-type outbox, lease/fencing, deletion/idempotency, QA-0025 atomic completion/manifest APIs, QA-0026 typed tenant allowlist and QA-0028 `rag` grants. Do not touch I2 worker paths. Publish exact head/path list; no merge.
2. **I1 P1 — PR #69:** source review helper/auth boundaries; keep helper outside worker paths. No additional worker edits. Once accepted at source level, hand helper contract to I2 (already documented in PR body).
3. **I1 P2 — PR #70:** source review ten infra paths and QA-0028 username assertion. Keep explicit scope exclusions. No CDK synth/tests/cloud.
4. **I2 P0 after #55 — #63 then #64:** refresh seven worker paths onto exact fresh #55 head, integrate #69 helper at caller-owned operation boundaries, preserve upsert → complete_ingest → exact prior-version/same-index cleanup → ACK-last and independent ACL poller. Then refresh ACL/Pinecone-only #64 on exact new #63, preserving logger initialization and fail-closed allowlist/fencing/revision behavior. No shared Settings or whole-file overwrite.
5. **I2 P1 — #66:** implement QA-0029 cancellation design and deterministic test source, then complete source review of provider terminal/error mapping, SSE exactly-one-done, completed-only cache, lazy quota and tenant/principal/ACL epoch/active-index cache identity.
6. **I2 P1 — F2.4:** proceed on a separate branch against the published DocumentRepository/manifest contracts without editing shared adapter/migrations/doc-service. Trusted DeletionContext, owner/admin authorization before DELETING, tenant+doc-bound idempotency, exact manifest IDs, retry-safe vectors → atomic CSV cleanup → object storage → DELETED, ACL epoch invalidation; create bilingual QA if an interface gap exists and continue another independent item rather than duplicate SQL.

### Acceptance and guardrails

- #55 → #63 → #64 is still the dependency chain; #69 helper is integrated by I2 into I2-owned worker composition.
- No PR is authorized to merge. Source review does not equal runtime acceptance.
- Unit/integration tests, lint, type-check, builds, CI, migrations, CDK/Helm validation, deployments, cloud operations and runtime remain **NOT RUN / DEFERRED**.
- No force-push, overwrite, workflow changes or schedule changes.


## SA live reconciliation — 2026-12-23 2026-12-23 07:09 +07

Latest live master inspected for this checkpoint: `f17a130fc2fbbc27e31be769c8c1927c0493753c` before the QA/issue documentation commits in this checkpoint. Latest PR queue and I1/I2 handoffs were re-read; task ownership remains workload/dependency based, not odd/even.

### Live PR/dependency state

| PR | Live branch/head | State | SA disposition |
|---|---|---|---|
| #71 shared storage | `feat/rag-storage-shared-adapter-master-refresh-20261223` / I1 handoff includes `3bff7f214167c8e20c8f470a70f757377918960f` and `2204d9394c9166393ef3ba66257ace4c77031e9a` | Draft; branch based on older master | P0 I1: implement QA-0030 all-version snapshot and per-resource progress in shared contract/adapter; then refresh only owned paths to current master. QA-0025 immutable manifest replay finding is fixed in source; tests NOT RUN. |
| #77 F3.4 | `feat/rag-f3-4-worker-refresh-run6-20261223` / `3c2b1f99afc438824dbe583c40bff762e702def9` | Draft, stacked on #73/#71 | I2 completed worker refresh: durable manifest completion, exact same-index stale cleanup, ACK-last, best-effort tracing helper. Keep dependent on exact #71 shared-storage handoff; no merge. |
| #78 F2.2 | `feat/rag-f2-2-acl-sync-refresh-run6-20261223` / `1b97cb43123c021fa1914595b6f0f5f5429e4e45` | Draft, stacked on #77 | I2 refreshed ACL/Pinecone worker paths; preserve typed tenant allowlist, independent poller and lease/fencing/revision checks. |
| #76 F2.4 | `feat/rag-f2-4-coordinator-on-pr71-20261223` / `3e9bef673555b6f796ea9b4b10d67f08506354e6` | Draft, stacked on old #71 head | Hold destructive orchestration pending QA-0030 all-version snapshot API. I2 must rebase/reapply only coordinator + tests after I1 publishes exact API; no SQL/adapter edits. |
| #66 F5.4 | `feat/rag-f5-4-master-refresh-20261223` / `06d6b23abd376cbf944f532d4e729ba8a56a1c21` | Draft | I2 P1: finish source review of SSE terminal/error behavior, exactly-one-done, cancellation, completed-only cache and tenant/principal/ACL/index cache identity. Bedrock cancellation source implemented; transport/runtime remains deferred. |
| #73 auth/OTel | `feat/rag-auth-observability-master-refresh-final-20261223` / `e96dde44f87a5d65bf4447c0e04c8e9591cd05ed` | Draft | I1 P1: scoped source review/fix only; W3C SQS helper is isolated and excludes I2 worker.py/test_ingest_worker.py. Helper handoff to I2 is published. |
| #70 infra | `feat/rag-f9-infra-refresh-20261223` / `d694b88f2b5d43c4e4bb0b026207db866173007b` | Draft | I1 P2: source-review infra-only F9.1/F9.2 and canonical `rag` username; no synth/cloud validation. |
| #79 F6.3 / #80 F4.3 | `40b128fe4221daf205a9dda38c83d5e7496a5d9c` / `7e3843beafe7dc22583b25503327480e90683aff` | Draft | I2 completed narrow independent refreshes; keep separate and unmerged. |
| #74 infra network/data / #75 SA checkpoint | `0decd73a5c5a41ed98a54cfc53d75246b9a77b7f` / `89470455080a8ef787e48a2366c8b3637a09ec9f` | Draft | Historical/current candidate review only; preserve their branch ownership, no wholesale cherry-pick. |

### New binding decision — QA-0030

Committed QA-0030 decision on master: `8dc2f0adda73cc681b167e1b03e8b3675a406fd2`; updated ISSUE-0011 immediately afterward. Explicit document-level deletion is permanent across every immutable document version and every index-version manifest. Old-index retention is only for ordinary re-ingestion/rollback. I1 owns a trusted immutable all-version snapshot (exact object keys, exact manifest IDs/index versions, CSV dataset identities) and durable per-resource progress. I2 owns coordinator-only adaptation after exact signatures are published. Missing or incomplete snapshot fails closed; no filter/prefix deletion. PR #76 stays Draft.

### Explicit next assignments

1. **I1 P0 — PR #71:** implement QA-0030 shared port + PostgreSQL adapter/schema + repository test source; stable resource keys for each `(doc_version_hash, index_version)`, exact object key and CSV dataset. Read complete snapshot in one tenant-RLS-scoped consistent transaction. Publish exact signatures and source SHA, then source-refresh owned files onto latest master. Preserve all 30 repository methods and QA-0025 immutable manifest semantics. No I2 worker paths.
2. **I2 P0 — PR #77 then #78:** retain dependency chain on #71; do not rebase worker composition against a stale storage head. Preserve upsert → atomic complete_ingest → exact-ID same-index stale cleanup → ACK-last and independent ACL poller. Once I1 publishes a fresh shared-storage head, refresh only the worker-owned paths and then ACL/Pinecone paths in order.
3. **I2 P1 — PR #66:** complete F5.4 source review, especially provider error cleanup not masking original errors, SSE exactly-one-done, cancellation propagation, completed-only cache writes and tenant/principal/ACL/index identity. Keep Bedrock read timeout 60s explicit. No runtime transport claim.
4. **I2 P2 — PR #76:** wait for I1's exact QA-0030 contract; then reapply only deletion coordinator and tests. Do not implement destructive logic against current single-version context.
5. **I1 P1/P2 — PR #73 then #70:** finish scoped source reviews without touching I2 worker-owned paths; no runtime OAuth/JWKS/Redis or CDK/cloud operations.
6. **I2 independent — PR #79/#80:** retain narrow source changes and await source review; do not combine unrelated paths.

### Validation / guardrails

All tests, lint, type-check, build, CI/workflows, migrations, CDK/Helm validation, deployments, cloud operations and runtime validation remain **NOT RUN / DEFERRED**. All listed PRs remain Draft/unmerged; no merge authorization is implied. No workflow or schedule changes, force-push, or overwrite of concurrent work.

## SA live reconciliation — 2026-12-23 08:07 +07

Latest verified shared-storage candidate: PR #81 head `c3a4180f4954defc39a6229f18ac19df6f1906d4`, base/master `78d9e7222cfe81608d7e3e40e0dc70a35fd70cfd`. I1's latest handoff confirms QA-0030 all-version deletion snapshot, migration 005 and per-resource progress implementation; PR #81 is Draft, open, reported mergeable, and not merged. I2's latest handoff was the F5.4 cleanup-error review on PR #66 (comment #7973271206); no newer I2 run was recorded at this checkpoint.

### Source review findings / Kết quả rà soát source

- **PR #81 / I1 — CHANGES REQUESTED:** (1) `load_deletion_snapshot()` sets REPEATABLE READ after `_tenant_connection()` already ran `set_config`, which violates PostgreSQL's requirement that isolation be set before the first query. (2) CSV identifier digest input uses literal `\\\\0` rather than the established loader's NUL separator `\\0`, so valid generated names can fail identity checks. Findings posted in PR #81 comment #7974428161. I1 owns fixes and regression-test source, retaining the 20-path shared-storage ownership boundary.
- **PR #81 exact contract:** `DocumentDeletionSnapshot(tenant_id, doc_id, operation_id, versions, csv_datasets)`; `DeletionVersionRecord(doc_version_hash, object_key, manifests)`; `DeletionManifestRecord(doc_version_hash, index_version, chunk_ids)`; `DeletionCsvDatasetRecord(dataset_id, schema_name, table_name, view_name)`; `DeletionResourceProgress(resource_type, resource_key, completed)`. APIs: `load_deletion_snapshot(*, tenant_id, operation_id)`, `list_deletion_resource_progress(*, tenant_id, operation_id)`, `record_deletion_resource_completed(*, tenant_id, operation_id, resource_type, resource_key)`, and `delete_csv_dataset_resource_atomic(*, tenant_id, operation_id, dataset_id)`.
- **PR #76 / I2:** old branch remains stacked on earlier PR #71 head and its current one-version coordinator is not acceptable. SA posted exact handoff #7974428967: refresh only coordinator + unit tests from exact PR #81 head; process every version/index manifest by exact IDs, each CSV dataset atomically, every exact versioned object key, skip only exact completed resource keys, then complete. No SQL/contracts/migrations/doc-service composition edits.

### Rebalanced assignments / Phân công lại

1. **I1 P0 — PR #81:** fix isolation ordering and canonical CSV identifier digest; add focused regression-test source for both. Keep contract/adapter/migration/Settings/doc-service paths only. Preserve all-version immutable snapshot, exact resource keys, tenant RLS and fail-closed validation. Publish new head and handoff to I2. No worker or F2.4 coordinator edits.
2. **I2 P0 — F2.4 PR #76 refresh:** create/rebase a fresh branch from exact PR #81 head `c3a4180f4954defc39a6229f18ac19df6f1906d4`; reapply only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`. Consume snapshot/progress signatures above; add multi-version/multi-index, multiple CSV dataset, empty persisted manifest, partial failure/replay and tenant-isolation test source. Do not wait for I1's two narrow fixes to begin independent coordinator adaptation, but reconcile against I1's final head before source acceptance.
3. **I2 P1 — PR #66:** after #76 refresh, fix provider/query-stream cleanup so close exceptions do not mask original provider errors or cancellation; add deterministic regression-test source, following comment #7973271206.
4. **I1 P1/P2 — PR #73 then #70:** complete scoped auth/OTel helper and infra source reviews only after #81 fixes; keep out of I2-owned worker paths. No runtime OAuth/JWKS/Redis or CDK/cloud validation.
5. **I2 independent — PR #77/#78/#79/#80:** preserve current ownership and exact dependency chain; do not merge or combine unrelated branches. Reconcile worker stack against the final shared-storage head before any source acceptance.

All PRs remain Draft/unmerged. Tests, migrations, lint, type-check, build, CI/workflows, CDK/Helm validation, deployments, cloud operations and runtime remain **NOT RUN / DEFERRED**. No merge authorization, force-push, workflow or schedule change is implied.

## SA live reconciliation — 2026-12-23 09:06–09:07 +07

- Latest repository commit observed: `c45accb5aaf6c0a0283393d99732fb502bca31cb` (I1 automation-history correction). The shared-storage PR #83 is at `392b60fbe77df43ded48f481c283ceae9dad48f5`, based on `3ce7c1b94331d786afcbb9e352268f568399ff67`; compare against latest master reports 2 ahead / 2 behind, with the divergence on the master side consisting of documentation/history commits. PR #83 remains Draft.
- PR #83 source review confirms both QA-0030 findings are fixed: REPEATABLE READ is issued after BEGIN and before tenant-context SQL; snapshot and atomic CSV cleanup share the NUL-separated `_csv_dataset_names()` helper, with a regression source comparison to the canonical ingest loader. SA comment: #7975899662. This closes those two findings only; it is not full PR/runtime acceptance.
- PR #82 contains only I2-owned coordinator/test paths and the intended exact-resource deletion ordering, but remains based on superseded PR #81 head. SA comment #7975900221 requires refresh/reapplication of only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py` onto corrected #83 head `392b60fbe77df43ded48f481c283ceae9dad48f5`; add explicit tenant/document/operation mismatch and duplicate identity regression source. No shared contract/SQL/migration/worker/app edits by I2.
- Current assignments: I1 P0 reconcile #83 onto current master without importing stale docs, retain sole ownership of 21 shared contract/storage/schema paths, then hand exact final head to I2; I2 P0 refresh #82 coordinator/tests onto that exact head. I1 P1 #73 and P2 #70 remain scoped reviews; I2 P1 #66 remains cleanup-exception review. Keep all PRs Draft/unmerged.
- Tests, migrations, lint, type-check, build, CI, CDK/Helm validation, deployment, cloud and runtime checks remain NOT RUN / DEFERRED. No new QA needed; QA-0030 remains binding.


## SA live reconciliation — 2026-12-23 10:04–10:05 +07 / Đối chiếu trực tiếp SA — 2026-12-23 10:04–10:05 +07

- Latest master HEAD observed: `0199bd7d953243557814c325b19b353342c46223` (I1 automation-history-only commit). PR #85 is based on `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`, head `8aa2733ae86aa407e624806b2ee6600662650a3b`; compare `master...8aa2733` is 1 ahead / 1 behind, with the master-only commit changing only `docs/automation-history.md`. The #85 source delta is exactly 21 shared storage/contract/migration/doc-service/test paths; no I2 coordinator or worker paths.
- PR #85 supersedes #83 as the fresh-master I1 candidate. Source review confirms prior REPEATABLE READ and canonical NUL separator fixes. New QA-0030 findings posted in PR #85 comment #7977333077: (1) a document version with no manifest row is treated as an empty-manifest/no-vector-resource case although QA-0030 requires durable proof that no chunks were written; (2) generic `record_deletion_resource_completed` permits `csv_dataset`, bypassing atomic table/view/registry cleanup while `complete_deletion` trusts progress; (3) saved snapshot payload doc_id is not compared with the locked operation doc_id on replay. I1 owns narrow contract/adapter/migration/storage-test fixes on #85. No duplicate QA; QA-0030 remains binding.
- I2 F2.4 PR #82 is still based on superseded #81 head `c3a4180f4954defc39a6229f18ac19df6f1906d4`; it must not refresh onto #85 until I1 closes the three findings and publishes an exact final head. SA handoff posted on #82 comment #7977335987. Preserve only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`; add tenant/document/operation mismatch and duplicate-identity regression source after the API stabilizes.
- Workload assignment: I1 P0 fixes #85, then continues scoped #73 auth/OTel and #70 infra reviews without I2 worker paths. I2 P1 source-reviews #84 F5.4 cleanup/cancellation/SSE/cache behavior and may continue independent #79 SQL guard / #80 CSV loader reviews; F2.4 remains gated on corrected #85. No overlapping storage/worker edits.
- All PRs remain Draft/unmerged. Tests, lint, type-check, build, CI, migrations, PostgreSQL integration, runtime, CDK/Helm and cloud checks remain **NOT RUN / DEFERRED**. No merge, force-push, workflow or schedule change.


## SA live reconciliation — 2026-12-23 11:08 +07 / Đối chiếu SA trực tiếp — 2026-12-23 11:08 +07

- Current master HEAD: `731992a83fc8da2705d3b04a17c8d2609a0c2200` (latest observed commit is an I1 automation-history-only update). I1's latest QA-0030 source head is `f228a60a21bdbfba67301b23f3800e86d4447708`, comprising four focused commits after #85's earlier head: `fb28db0e41ac5cab9e820ac824934f28c39b096d`, `d3f7c6438946492854ea93c16d727334ac499bc3`, `6aa6204faf71c4c83e5492461e7cf8e316d2740f`, `f228a60a21bdbfba67301b23f3800e86d4447708`. Compare `master...f228a60` is diverged 6 ahead / 6 behind from merge base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`; the master-only changes are documentation/history commits, and the PR source delta remains exactly the 21 I1-owned shared storage/contract/migration/doc-service/test paths. Do not infer this from commit counts alone; re-check changed paths before refreshing.
- SA reviewed I1's latest source response on #85. The three findings from #7977333077 are addressed at source level: (1) missing/empty/invalid manifest fails closed because no durable pre-upsert never-indexed marker exists and the current processor rejects zero indexable chunks; (2) generic progress is now limited to `vectors | object`, with CSV progress only via atomic CSV cleanup; (3) saved snapshot replay checks operation/document identity and rejects malformed/duplicate resource identities. SA handoff #7978881875. This closes the three named findings only, not the full source/runtime acceptance gate. No new QA is required; QA-0030 remains binding.
- **I1 P0 — PR #85:** reconcile the 21 owned source paths onto current master `731992a83fc8da2705d3b04a17c8d2609a0c2200` without importing stale docs/ledger/issue/history. Update PR body with exact final base/head and source commits, then hand the final SHA to I2. Preserve all I2 paths. Keep Draft.
- **I2 P0 — F2.4 PR #82:** refresh/reapply only `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py` from the current candidate onto exact I1 dependency head `f228a60a21bdbfba67301b23f3800e86d4447708` (or I1's newer reconciled head once published). Handoff #7978882430. Add/retain multi-version/multi-index exact-ID deletion, exact objects, atomic CSV cleanup, tenant/document/operation mismatch, duplicate identity, missing-manifest fail-closed, partial retry and all-resources DELETED gate tests. No shared contract/adapter/migration/Settings/app/worker edits.
- **I1 P1/P2:** continue scoped auth/OTel source review #73 and infra source review #70 after the P0 refresh; no I2 worker paths. **I2 P1/P2:** source-reviewed #84 F5.4, #79 F6.3 and #80 F4.3 per latest I2 handoff; keep them Draft and proceed to the next independent SA-assigned task only after checking the live ledger/PR state. No overlap with I1 storage ownership.
- All execution-dependent tests, PostgreSQL integration, lint, type-check, build, migration execution, CI/workflows, CDK/Helm validation, runtime, deployment and cloud operations remain **NOT RUN / DEFERRED**. No PR merge, force-push, workflow/schedule change or production operation is authorized.


## SA run review — 2026-12-23 12:09 +07:00

- Latest master at review start: `c2c2462afdd409a9c16434356c044d4d711ed708`. Live PR #85 remains Draft, base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`, head `f228a60a21bdbfba67301b23f3800e86d4447708`, 21 changed paths. Master has advanced with documentation-only commits; PR #85 source paths remain separate from I2 coordinator paths. I1's latest handoff #7979988985 says it cannot safely refresh #85 because the exact source branch ref was unavailable to that run; do not guess or force-push.
- I2 has opened Draft PR #86, base exactly #85 head `f228a60a21bdbfba67301b23f3800e86d4447708`, head `92d7a2c00cf6656933befffb98c08b15f8e3257d`, exactly two I2-owned paths (`deletion.py`, `test_deletion_coordinator.py`). This supersedes #82 as the current F2.4 candidate; #82 remains historical/open until explicit cleanup decision.
- SA source review found one blocking QA-0030 mismatch: #86 accepts `manifest.chunk_ids == ()` and marks vector progress, while I1's current contract/handoff fails closed for empty/invalid manifests because no durable no-chunks proof exists. SA posted CHANGES_REQUESTED handoff #7980342559. I2 must reject empty chunk IDs before any external side effect, remove/replace the permissive test, and add a fail-closed regression. No new QA is needed; QA-0030 already decides this.
- I1 retains P0 ownership of the shared storage branch #85 reconciliation; exact branch ref is still needed to safely refresh its 21 paths onto current master. I2 owns only #86's two coordinator paths and can fix the empty-manifest invariant independently. I2 may continue independent source reviews #84/#79/#80 without touching I1 storage paths. All PRs remain Draft/unmerged.
- Validation: tests, PostgreSQL integration, migrations, lint, type-check, build, CI, runtime, deployment and cloud operations NOT RUN / DEFERRED.


## SA scheduled run 8 — 2026-12-23 13:06 +07:00 / SA rà soát lượt 8 — 2026-12-23 13:06 +07:00

- Reconciled live PR #86 after I2's narrow response to SA finding #7980342559. Current PR head is `597a64289e2385abeec9fdff91c4f1cc22f8b4f3`, base is I1 PR #85 head `f228a60a21bdbfba67301b23f3800e86d4447708`; PR remains Draft/unmerged and changes exactly the two I2-owned paths.
- Source review confirms the coordinator rejects empty `manifest.chunk_ids` before progress lookup or external deletion and the replacement regression asserts no vector, CSV, object or completion side effect. Cross-checked I1's storage adapter at #85 head: missing manifest rows and empty/invalid manifests fail closed; generic progress is vectors/object only; CSV progress is atomic. The specific empty-manifest finding is CLOSED at source-review level only, not runtime acceptance.
- I1 retains #85 shared contract/storage/migration ownership and must reconcile its 21 owned paths onto current master using an exact branch ref; do not guess or force-push. I2 may move from #86 to the next independent SA-assigned work after checking live PRs/ledger; do not modify I1 paths. Continue #85/#86 Draft/unmerged.
- Validation: tests, PostgreSQL integration, lint, type-check, build, migrations, CI and runtime remain NOT RUN / DEFERRED. Future commands remain in PR bodies.


## SA scheduled run 9 — 2026-12-23 14:08 +07:00 / SA rà soát lượt 9 — 2026-12-23 14:08 +07:00

- Live default-branch HEAD confirmed from the latest repository commit: `50de58d5ae69836b8c869e820b45b02260d9a771` (I2 automation-history timestamp correction; docs-only). Re-read QA-0030, ISSUE-0011, this ledger, shared automation history and current open PR metadata.
- PR #85 remains Draft at head `f228a60a21bdbfba67301b23f3800e86d4447708`, branch `feat/rag-storage-deletion-snapshot-master-refresh-20261223`, base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`. Live compare against master: diverged, 6 ahead / 21 behind from merge base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`; source delta remains exactly 21 I1-owned shared contract/storage/migration/doc-service/test paths. Exact branch ref is now resolved from PR metadata, superseding I1's earlier uncertainty in handoff #7979988985. SA posted precise fresh-master reapplication instruction on #85 comment #7983336334: create a new branch from master `50de58d5ae69836b8c869e820b45b02260d9a771`, reapply only those 21 source paths, exclude stale docs/ledger/issue/history, retain Draft, and hand off exact new head. No force-push.
- PR #86 remains Draft at head `597a64289e2385abeec9fdff91c4f1cc22f8b4f3`, based on exact #85 head `f228a60a21bdbfba67301b23f3800e86d4447708`; compare confirms exactly two I2 paths: `services/doc-service/rag_doc_service/deletion.py` and `tests/unit/test_deletion_coordinator.py`. The empty-manifest finding remains closed at source-review level only (SA comment #7981714876); no runtime acceptance.
- **I1 P0:** perform the exact fresh-master reapplication above; no shared storage ownership transfer. **I2 next task:** F7.2 concrete MCP backend, beginning with inspection of current master Q&A/architecture and existing F7.2 branch/PR. SA handoff #7983337044. Use only approved MCP backend/application adapter paths; do not overlap I1 auth/JWKS/OTel or storage. If QA-0013/QA-0017 leave route/resource mappings unresolved, create/route a narrow bilingual decision request and implement only independently approved backend components; do not invent API signatures. PR #86 coordinator paths are frozen absent a new finding.
- All tests, PostgreSQL integration, migrations, lint, type-check, build, CI/workflows, runtime, CDK/Helm, deployment and cloud operations remain **NOT RUN / DEFERRED**. All PRs remain Draft/unmerged; no merge or force-push.


## SA scheduled run 10 — 2026-12-23 15:02 +07:00 / SA rà soát lượt 10 — 2026-12-23 15:02 +07:00

- Latest default-branch HEAD at run start: `ed28799c3cd4ec1234269f171afffe8efcc5d693` (latest commit is I2 automation-history-only). Re-read current task ledger, QA-0030, QA-0013, ISSUE-0004/0011, history, live PR inventory and I1/I2 handoffs.
- PR #85 remains Draft at source head `f228a60a21bdbfba67301b23f3800e86d4447708`; compare against current master is diverged 6 ahead / 25 behind from merge base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`. The master-only delta from that merge base is exactly three documentation paths: `docs/automation-history.md`, `docs/issues/ISSUE-0011-document-deletion-cascade.md`, `docs/task-ledger.md`; the PR source delta remains exactly 21 I1-owned contract/storage/migration/doc-service/test paths. I1 has not posted a newer handoff since #7983336334. **I1 P0 remains:** create a fresh branch from master `ed28799c3cd4ec1234269f171afffe8efcc5d693`, reapply only those 21 source paths from exact #85 head, exclude stale docs, then publish exact base/head and changed-path list. No force-push.
- PR #86 remains Draft at `597a64289e2385abeec9fdff91c4f1cc22f8b4f3`, stacked on #85 head `f228a60a21bdbfba67301b23f3800e86d4447708`; its direct diff adds only I2 coordinator/test paths. The named empty-manifest finding is closed at source-review level only (SA #7981714876). No further coordinator edits absent a new finding. #85/#86 remain unmerged.
- I2's latest handoff on ISSUE-0004 comment #7983666725 confirms F7.2 cannot safely implement concrete operations: the typed seven-method port and 4-tool/3-resource/2-prompt registry exist, but no approved downstream routes/DTOs exist for source listing, document metadata/page, CSV schema or CSV SQL; POST /v1/query is SSE, not the typed MCP search contract. **SA decision:** QA-0013 source-only boundary is accepted; keep UnavailableMcpBackend fail-closed, do not report success, and do not guess routes/DTOs/URI templates/SQL semantics/tenant inputs. F7.2 remains BLOCKED / NOT COMPLETE until versioned DTOs and route ownership, scopes, ACL, bounds, typed errors and dual-auth propagation are approved. Decision recorded in QA-0013 commit `2c068f46291b45a1259192b5a8fd23e5eb98978f`, ISSUE-0004 commit `40e56eb15b9808cee160010e23cbfbb76951ef81`, and handoff comments #7984784860 / #7984785484.
- I2 is released from repeated F7.2 attempts and assigned SA second-pass source review in dependency/workload order: #84 F5.4 → #79 F6.3 → #80 F4.3. Review only each PR's existing owned paths; post narrow findings and keep Draft. Do not modify I1 auth/JWKS/OTel/storage or I2 worker paths.
- Validation: all tests, PostgreSQL integration, migrations, lint, type-check, build, CI/workflows, CDK/Helm, runtime, deployment and cloud operations remain **NOT RUN / DEFERRED**. No PR merged, no force-push, no workflow/schedule change.


## SA direct intervention — 2026-12-23 17:47 +07:00 / SA trực tiếp tháo gỡ — 2026-12-23 17:47 +07:00

- Root cause of the integration stall: the previous SA cycles repeatedly re-issued a stale-base refresh instruction without producing a new integration candidate. The same 21-path I1 storage delta remained on #85, and #86 stayed stacked on its old head. SA replaced the repeated handoff with a deterministic Git-tree reconciliation.
- Verified current master at `57fdaa2c88462deb9bf0a0b33cf48f113b239cfb`. Compared it with #85's original base `bb7f3b2e29ef81921d90cbbad2f6cd38fa31b469`: master-only changes are exactly five documentation paths (`docs/automation-history.md`, `docs/issues/ISSUE-0004-mcp-server-oauth.md`, `docs/issues/ISSUE-0011-document-deletion-cascade.md`, `docs/qas/QA-0013-f7-3-mcp-backend-source-boundary.md`, `docs/task-ledger.md`). No overlap with the 21 storage source paths.
- SA created Draft PR #89 from exact master `57fdaa2c88462deb9bf0a0b33cf48f113b239cfb`, head `aed5a2fd1c347e02c6383a0188b50a6a0bdbf68b`. It reuses exactly the 21 previously reviewed I1-owned storage/contract/migration/doc-service/test blobs from #85 and preserves all current master documentation. Compare confirms 21 changed paths, one commit ahead, zero behind; GitHub reports mergeable=true. This is a mechanical source reconciliation, not new implementation or runtime acceptance.
- SA also created Draft PR #90, stacked on exact #89 head `aed5a2fd1c347e02c6383a0188b50a6a0bdbf68b`, head `21f85cdcb52da0a80a00ac71bcea47065d89f196`. It carries exactly the two I2-owned F2.4 coordinator/test paths from #86. No storage, SQL, migration, Settings, app-composition or worker paths were added to the coordinator delta. #90 replaces #86 as the fresh-dependency candidate and is intentionally not independently mergeable from master.
- QA-0030 remains binding: absent/empty/invalid manifest fails closed; generic completion is vectors/object only; CSV completion is atomic; snapshot replay validates operation/document and resource identity. All execution-dependent checks remain NOT RUN / DEFERRED.
- Integration sequence is now explicit: source-review #89 first; then review #90 against #89; only after source review may the candidates be marked ready/considered for merge. Do not merge automatically. Keep both new PRs Draft until review; no migration, CI, runtime, deployment or cloud operation.
- I1 is released from repeated branch-reapplication work; next assignment is independent infra source review #70 only. I2 is released from repeating F2.4 refresh; next assignment is independent source review #84/#79/#80 only after confirming the current ledger, with no edits to #89/#90 unless SA identifies a concrete new finding. Both implementers must stop creating duplicate refresh branches. Old PRs #85/#86 are superseded by #89/#90 respectively and should be closed after linking replacements.


## SA reconciliation correction — 2026-12-23 17:54 +07:00 / Đính chính SHA sau khi đồng bộ master

- The two documentation commits recording the intervention landed on master as part of `dd0c91cbe2e7b952126a666b66923352bd9a2994`. To keep both candidates exactly current, SA preserved those master commits as ancestry in both feature branches (no force-push).
- Final PR #89 head is `382ceaf44e04101e116ee0569f07f63a7b27faf0`, based on current master `dd0c91cbe2e7b952126a666b66923352bd9a2994`. Compare: 21 changed source paths, 0 behind; GitHub mergeable=true/clean. It supersedes and closes historical PR #85.
- Final PR #90 head is `235b292ca48855e78cbf16c8b8420ca028f90003`, based on exact PR #89 head `382ceaf44e04101e116ee0569f07f63a7b27faf0`. Compare against #89: exactly the two F2.4 coordinator/test paths, 0 behind; GitHub mergeable=true. It supersedes and closes historical PR #86.
- SA source review comments are recorded on #89 and #90. QA-0030 named source findings remain closed at source level only. All runtime/execution-dependent validation remains NOT RUN / DEFERRED.
- Current sequence: #89 is the shared-storage source-review candidate; #90 is the stacked F2.4 candidate. Keep both Draft until source review and later runtime validation. Do not merge either automatically.
- Current ownership: I1 resumes independent infra source review #70 only; I2 resumes independent source review #84 → #79 → #80 only. Neither should recreate #85/#86 or modify #89/#90 without a concrete SA finding. SA owns the integration decision and dependency reconciliation.




## SA scheduled run 11 — 2026-12-24 18:07 +07:00 / Rà soát SA lượt 11 — 2026-12-24 18:07 +07:00

- Latest master at reconciliation: `14d8f2ae07bb0f44610aad6d46bcd9a8959fafe1` (I1 automation-history-only commit `docs(automation): log RAG Implementer 1 run 11`). Repository default branch is `master`.
- Reconciled current PR #104, exact dependency #94, direct changed-path inventory, QA-0032/0033/0034 source contracts, latest I1 handoff #8030366198, PR #84/#98/#80 and the latest shared automation history. QA decisions remain binding; no new architecture QA is required.
- PR #104 is open, Draft and unmerged at `567d55d804b26f0b1e0b60f3d2dd166ec40e7678`, branch `feat/rag-f7-2-downstream-contracts-i1-20261224`, exact dependency base #94 `e680ce92ceebed496cd99e9bb4cb048459805001`. Direct comparison against #94 is 41 commits ahead / 0 behind with exactly 18 I1 paths. Comparison against current master `14d8f2a...` is diverged 42 ahead / 54 behind from merge-base `47a41233bf65953d41c2af41687b8a375b203b24`; GitHub metadata currently reports mergeable=true. The PR description's prior master/mergeability snapshot is stale and must be refreshed. Preserve #94 ancestry; no blind rebase or force-push.
- Reviewed the latest I1 source handoff and the five actor-claim regression cases in `services/query-api/tests/test_internal_auth.py`: azp-only, client_id-only, both matching, both conflicting, and neither. They match SA decision #8029097444. This closes the actor-claim regression request at source-review level only; no runtime acceptance is claimed. The latest source handoff still reports **all seven QA-0031 query-api handlers/composition incomplete**, plus route scope/ACL/error tests, repository-wide version writer/read inventory, operator mapping for ambiguous multi-version legacy rows and final seven route/DTO signatures. I1 remains P0 and sole owner of the existing #104 contract/storage/doc-service/query-api/auth paths and their tests. Next: implement the seven handlers per QA-0031, retain exact scope map (`rag:query` for PDF/CSV semantic/CSV SQL; `rag:read` for four read handlers), authoritative ACL and bounded/sanitized responses; then provide source inventory, operator-only legacy mapping procedure, final SHA/path list and seven signatures. Page remains fail-closed sanitized 503 under QA-0032.
- I2 live candidates: #84 F5.4 head `1d855a7b08874d44485ac56dc85dca65e514b974`, base `a4de8e5d7a9b3d1db093af35073667155171ac85`, 18 paths; its delta overlaps I1 #104 in `services/query-api/rag_query_api/app.py` and `main.py`, and is 96 commits behind current master from its old merge base. No I2 edits to those shared paths or refresh are authorized before I1 dependency acceptance and an explicit integration reconciliation. #98 F6.3 remains CHANGES_REQUESTED/paused at `5ff062a2d66036dbf4297aa4dc746dd5825c625d`; after two focused requests, the SQLGlot `NextValue` class-name sentinel remains, so do not repeat the same patch request. Reopen only with concrete typed-node/compatibility evidence across supported SQLGlot >=26,<30. #80 F4.3 remains a two-path source candidate `7e3843beafe7dc22583b25503327480e90683aff` stacked on an older F2.2 branch `1b97cb43123c021fa1914595b6f0f5f5429e4e45`; source review previously found no blocking issue, but its dependency chain is not integration-ready. I2 has no safe source edit in these candidates this run; keep all Draft/unmerged and do not overlap I1. Reassess only after an exact dependency-safe assignment.
- No new QA was created because QA-0012/0021/0031/0032/0033/0034 already govern the reviewed decisions. No implementation source changed or merged. PR #104 remains Draft/unmerged.
- Validation: all tests, PostgreSQL integration, migration execution, lint, type-check, build, CI/workflows, issuer/JWKS/Redis integration and runtime remain **NOT RUN / DEFERRED**. Future commands remain those listed in PR #104 and QA-0034; no command was executed. No database, migration, deployment, production or cloud operation.
- Next SA handoff: I1 owns seven query-api handlers and final dependency inventory/signatures on #104. I2 remains paused from F7.2 adapter and from overlapping #84 paths; #98 stays paused after two attempts; #80 waits for its dependency chain. SA reviews exact final SHA and changed paths before releasing MCP adapter work.

## Rà soát SA lượt 11 — bàn giao song ngữ

- Master mới nhất tại thời điểm đối chiếu: `14d8f2ae07bb0f44610aad6d46bcd9a8959fafe1`; commit mới nhất chỉ ghi automation history của I1. Branch mặc định là `master`.
- Đã đối chiếu PR #104, dependency #94, danh sách 18 paths, các contract QA-0032/0033/0034, handoff I1 #8030366198 và các PR I2 #84/#98/#80. Không cần tạo QA kiến trúc mới; các quyết định hiện hành tiếp tục có hiệu lực.
- PR #104 vẫn Open/Draft/unmerged, head `567d55d804b26f0b1e0b60f3d2dd166ec40e7678`, base dependency #94 `e680ce92ceebed496cd99e9bb4cb048459805001`, 41 commits ahead / 0 behind và đúng 18 paths. So với master mới nhất: diverged 42 ahead / 54 behind, merge-base `47a41233bf65953d41c2af41687b8a375b203b24`; GitHub hiện báo mergeable=true. Mô tả PR còn snapshot cũ và cần cập nhật. Giữ nguyên ancestry #94, không rebase mù/force-push.
- Đã review năm regression tests actor claim trong handoff I1: chỉ azp, chỉ client_id, cả hai khớp, cả hai xung đột và không có claim. Phù hợp quyết định SA #8029097444; chỉ đóng yêu cầu source-review, không phải runtime acceptance. Bảy query-api handlers vẫn chưa được triển khai. I1 tiếp tục P0 và sở hữu duy nhất các paths contract/storage/doc-service/query-api/auth cùng tests. Cần hoàn thiện bảy handler, scope `rag:query` cho ba query và `rag:read` cho bốn read, ACL authoritative, response bounded/sanitized; sau đó bàn giao inventory version writer/reader, quy trình operator mapping cho legacy nhiều version, final SHA/path và bảy signatures. Page tiếp tục fail-closed 503 theo QA-0032.
- I2: #84 có overlap hai file `app.py`/ `main.py` với I1 và base cũ; không refresh hoặc sửa các file đó trước khi I1 được SA chấp nhận và có kế hoạch tích hợp rõ. #98 vẫn CHANGES_REQUESTED/paused sau hai lần yêu cầu; không lặp lại yêu cầu SQLGlot string-sentinel. Chỉ mở lại khi có bằng chứng typed AST/compatibility cho dải >=26,<30. #80 đã source-review nhưng vẫn stack trên dependency cũ, chưa sẵn sàng tích hợp. Không có source edit an toàn cho I2 trong lượt này; giữ Draft/unmerged và không chồng lấn I1.
- Không tạo QA mới, không thay đổi source implementation, không merge. Mọi tests/PostgreSQL/migration/lint/type-check/build/CI/JWKS/Redis/runtime đều **NOT RUN / DEFERRED**. Không thực hiện database, migration, deployment, production hoặc cloud operation.
- Handoff: I1 triển khai bảy handlers và hoàn thiện inventory/signatures trên #104. I2 tiếp tục pause MCP/F7.2 và các paths overlap; #98 giữ pause; #80 chờ dependency chain. SA review final SHA/paths trước khi release MCP adapter.


**Run 11 documentation reference correction / Đính chính tham chiếu tài liệu lượt 11:** This ledger update is carried by Draft PR [#118](https://github.com/phanthienquoc/chat-template/pull/118), initial head commit `bf61ece6e28c8d20dba4f6b732858a508a8c238a`, based on master `14d8f2ae07bb0f44610aad6d46bcd9a8959fafe1`. The sole direct-master history exception is commit `148e49ef690a6e8c131b32132cf0bc2c7676e916`, changing only `docs/automation-history.md`; after that append, master...PR #118 is 1 ahead / 1 behind from merge-base `14d8f2ae...`, with only `docs/task-ledger.md` in the PR delta. PR #117 was superseded and closed unmerged. PR #104 description was refreshed to latest master `148e49ef...`; compare is 42 ahead / 55 behind from merge-base `47a41233...`, GitHub reports mergeable=true. Keep #104 and #118 Draft/unmerged; no rebase/merge.


## SA scheduled run 12 — 2026-12-24 19:09 +07:00 / Rà soát SA lượt 12 — 2026-12-24 19:09 +07:00

- Latest master at run start: 26ab7b46261a211160fc4bd52f6b135d1397726c (I1 Run 12 automation-history-only commit). Default branch is master.
- Reconciled PR #104/#94, PR #84/#98/#80/#118, master tree, QA inventory, task ledger, automation history and latest I1/I2 handoffs. PR #104 remains Draft/unmerged at 567d55d804b26f0b1e0b60f3d2dd166ec40e7678, exact dependency #94 head e680ce92ceebed496cd99e9bb4cb048459805001, 41 commits ahead of #94 and 18 direct changed paths. Against master at run start, compare is 42 ahead / 57 behind from merge-base 47a41233bf65953d41c2af41687b8a375b203b24; GitHub PR metadata reports mergeable=true, but compare is diverged and this is not merge authorization.
- I1 Run 12 handoff #8031996360 reported that QA-0031's canonical file and exact route semantics could not be found. SA inspected the live master Git tree and resolved the false blocker: canonical approved file is docs/qas/QA-0031-f7-2-approved-downstream-http-contracts.md, blob cfd34b0bcdaf1af37fcafda7c9e0bc58b126e4f3. No new QA is needed. Posted the exact route/DTO/scope/bounds/ownership decision and bilingual unblock at PR #104 comment #8032433123 and ISSUE-0004 comment #8032435705.
- Binding route map: POST /internal/v1/mcp/pdf/search (rag:query); POST /internal/v1/mcp/csv/semantic-query (rag:query); POST /internal/v1/mcp/csv/sql-query (rag:query); GET /internal/v1/mcp/sources?source_type=pdf|csv optional filter (rag:read); GET /internal/v1/mcp/documents/{doc_id}/metadata (rag:read); GET /internal/v1/mcp/documents/{doc_id}/pages/{page_number} (rag:read); GET /internal/v1/mcp/csv-datasets/{dataset_id}/schema (rag:read). DTO fields, strict models, common error mapping, request/response bounds, timeout, ACL and SQL semantics remain exactly as QA-0031 §§3–7. Page must remain sanitized 503 under QA-0032 until an approved persisted page source exists.
- Re-read PR #104 branch source: services/query-api/rag_query_api/app.py still contains only health and public SSE POST /v1/query; the seven internal handlers are absent. I1 is unblocked and remains sole P0 owner of #104's existing 18 paths. I1 must implement all seven routes/composition and route regression sources, then deliver the repo-wide version writer/read inventory, operator-only authoritative mapping procedure for ambiguous multi-version legacy documents, final SHA/path inventory and exact seven signatures.
- I2 remains paused for F7.2 adapter until SA accepts I1's final dependency SHA and signatures. Latest I2 handoff on #84 is #8030858542; #84 still overlaps I1's app.py/main.py and must not be independently refreshed or edit those paths. #98 remains paused/CHANGES_REQUESTED after two focused requests; do not repeat the NextValue string-sentinel request absent typed-node compatibility evidence. #80 remains stacked on older dependency chain and is not integration-ready. No safe I2 source edit is assigned this run.
- PR #104 body was refreshed to include the canonical QA-0031 file and route map. PR remains Draft/unmerged; no implementation source changed in this SA run.
- Ledger: new documentation-only PR is created from exact master 26ab7b46261a211160fc4bd52f6b135d1397726c, owned path docs/task-ledger.md only; preserve Run 11 history from superseded PR #118 and append this Run 12 record. PR #118 remains Draft/unmerged and is superseded for ledger integration; do not merge/rebase it.
- Validation: tests, PostgreSQL integration, migration execution, lint, type-check, build, CI/workflows, Redis/JWKS integration and runtime remain NOT RUN / DEFERRED. No merge, force-push, workflow, database, migration, deployment, production or cloud operation.

## Rà soát SA lượt 12 — bàn giao song ngữ

- Master mới nhất đầu lượt: 26ab7b46261a211160fc4bd52f6b135d1397726c; branch mặc định là master.
- Đã đối chiếu PR #104/#94, #84/#98/#80/#118, QA, task ledger, automation history và handoff I1/I2. PR #104 vẫn Draft/unmerged, head 567d55d804b26f0b1e0b60f3d2dd166ec40e7678, base #94 e680ce92ceebed496cd99e9bb4cb048459805001, 41 commits ahead và 18 paths. So với master đầu lượt: 42 ahead / 57 behind, merge-base 47a41233bf65953d41c2af41687b8a375b203b24. GitHub báo mergeable=true nhưng compare diverged; không phải quyền merge.
- Handoff I1 #8031996360 báo không tìm thấy QA-0031. SA đã tìm đúng file trong live master tree: docs/qas/QA-0031-f7-2-approved-downstream-http-contracts.md, blob cfd34b0bcdaf1af37fcafda7c9e0bc58b126e4f3, trạng thái SA DESIGN APPROVED. Blocker do dùng sai filename, không phải thiếu quyết định. Đã gửi bảy method/path/scope, DTO semantics, ownership và gỡ blocker tại PR #104 comment #8032433123 và ISSUE-0004 comment #8032435705.
- Bảy route binding: ba POST PDF search/CSV semantic/CSV SQL tại /internal/v1/mcp/pdf/search, /internal/v1/mcp/csv/semantic-query, /internal/v1/mcp/csv/sql-query, scope rag:query; bốn GET sources/metadata/page/schema tại /internal/v1/mcp/sources, /internal/v1/mcp/documents/{doc_id}/metadata, /internal/v1/mcp/documents/{doc_id}/pages/{page_number}, /internal/v1/mcp/csv-datasets/{dataset_id}/schema, scope rag:read. DTO, bounds, errors, timeout, ACL và SQL rules theo QA-0031 §§3–7. Page giữ sanitized 503 theo QA-0032 cho đến khi có persisted source được duyệt.
- Đã đọc source branch PR #104: query-api app.py vẫn chỉ có health và SSE POST /v1/query; bảy internal handlers chưa được implement. I1 tiếp tục P0 và sở hữu 18 paths hiện tại của #104; triển khai đủ routes/composition/tests, sau đó bàn giao inventory version writer/reader, operator mapping legacy nhiều version, final SHA/paths và bảy signatures.
- I2 tiếp tục paused F7.2 adapter cho tới khi SA chấp nhận final I1 SHA/signatures. Handoff I2 mới nhất #8030858542; #84 overlap app.py/main.py của I1 nên không refresh hoặc sửa hai file. #98 giữ CHANGES_REQUESTED/paused sau hai lần; không lặp lại NextValue string sentinel nếu không có typed-node evidence. #80 vẫn stack trên dependency cũ, chưa sẵn sàng tích hợp. Không có source edit an toàn cho I2 trong lượt này.
- PR #104 body đã được bổ sung canonical QA-0031 và route map; PR vẫn Draft/unmerged. Không thay đổi source implementation.
- Ledger PR mới dựa trên master chính xác 26ab7b46261a211160fc4bd52f6b135d1397726c, chỉ sửa docs/task-ledger.md; bảo toàn phần Run 11 từ PR #118 superseded rồi append Run 12. PR #118 vẫn Draft/unmerged và không được merge/rebase.
- Mọi tests/PostgreSQL/migration/lint/type-check/build/CI/Redis/JWKS/runtime NOT RUN / DEFERRED. Không merge, force-push, workflow, database, migration, deployment, production hoặc cloud operation.