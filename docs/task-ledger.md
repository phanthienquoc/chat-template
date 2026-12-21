# RAG MVP implementation ledger

This ledger records task-level progress for the parallel implementation. The approved plan remains the source of scope and acceptance criteria. Task ownership is based on the numeric task ID in `docs/external/rag-mvp-plan.md`: Implementer 1 owns odd IDs; Implementer 2 owns even IDs.

| Task | Owner | Implementation status | Validation status | Notes |
|---|---|---|---|---|
| 1.1 — JWT/JWKS middleware and TenantContext | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | RS256/JWKS validation, scope checks and authoritative TenantContext; validation remains deferred. |
| 1.3 — Internal Client Credentials | Implementer 1 | Blocked / incomplete | NOT RUN / DEFERRED | Depends on authorization-server and RFC 8707/resource-indicator decision; see ISSUE-0004. |
| 2.4 — Document deletion cascade (Pinecone manifest, Postgres, S3) | Implementer 2 | Coordinator added on feature branch; end-to-end blocked | Unit tests authored; NOT RUN / DEFERRED | Repository-port coordinator enforces exact manifest IDs, retryable per-step progress, CSV cleanup before S3, and fail-closed missing manifest. Requires F2.1 durable repository + merged/validated F3.4. See [ISSUE-0011](issues/ISSUE-0011-document-deletion-cascade.md). |
| 3.2 — PDF text-layer + OCR parser | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Text-layer extraction, OCR fallback for scanned pages, mixed-PDF handling and page metadata. |\n| 3.4 — Dense+sparse upsert and durable chunk manifest | Implementer 2 | Manifest writer on open PR #18; end-to-end pending F2.1 | Unit tests authored; NOT RUN / DEFERRED | Tenant-scoped idempotent manifest upsert after Pinecone upsert; old-version cleanup and durable document-version prerequisite remain open. |
| 3.3 — Structure-aware PDF chunker | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Preserves table blocks and numbered sections; configurable 400–800 token target and 12.5% overlap. |
| 5.1 — Semantic vs analytical router | Implementer 1 | Implementation updated | Unit tests authored; NOT RUN / DEFERRED | Accent-insensitive Vietnamese analytical intent patterns plus English patterns; semantic default. |
| 5.3 — Grounded generation and citations | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | Evidence wrapped as untrusted data; citation output and optional reranking after ACL post-check. |
| 7.1 — MCP Streamable HTTP OAuth resource boundary | Implementer 1 | Implementation present | Unit tests authored; NOT RUN / DEFERRED | FastMCP Streamable HTTP host, JWT/JWKS validation, RFC 9728 metadata and session-manager lifespan. |
| 7.2 — MCP tools, resources and prompts | Implementer 2 | Capability surface registered; backend integration pending F7.3 | Unit/contract tests authored; NOT RUN / DEFERRED | Four tools, three resource templates, two prompts and `max_chars` bounding are registered; calls fail closed until the separate server-credential adapter is implemented. |
| 7.3 — Downstream server credentials | Implementer 1 | Blocked / incomplete | NOT RUN / DEFERRED | Depends on 1.3 Client Credentials integration; no credentials flow guessed. |
| 9.1 — CDK network/EKS foundations | Implementer 1 | Blocked / dependency pending | NOT RUN / DEFERRED | Waiting for approved infrastructure spike 0.5; no cloud resources changed. |
| 8.2 — Anthropic API + Pinecone Inference embedding/rerank preset | Implementer 2 | Adapter hardening and regression coverage expanded | Unit tests authored; NOT RUN / DEFERRED | Factory and provider adapters exist; added sparse vector consistency, finite embedding values, rerank index/score validation, duplicate detection and 429 mapping tests. |
| 9.3 — Helm chart for services, Redis and eval CronJob | Implementer 1 | Partial implementation; acceptance pending | Helm lint/template NOT RUN; unit tests NOT RUN / DEFERRED | Chart/templates and staging values added; eval runner image/entrypoint and render validation remain outstanding. |
| 10.2 — Cross-tenant leak, ACL revoke, cache isolation and SQL AST bypass | Implementer 2 | Security regression coverage expanded | Unit/integration tests authored; NOT RUN / DEFERRED | Added immediate document-access revocation, same-tenant principal cache isolation, dataset allowlist isolation, and SQL AST bypass cases. Existing tenant RLS and retriever post-check tests remain in place. |
| 11.1 — OTel trace context and audit log | Implementer 1 | Partial implementation | Unit tests authored; NOT RUN / DEFERRED | W3C trace/request context and query audit wired; SDK/exporter and complete MCP/ACL/SQL audit coverage remain open; see ISSUE-0010. |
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


## Implementer 2 — F2.4 deletion coordinator / Bộ điều phối xóa tài liệu F2.4 — 2026-12-22

- Created `feat/rag-mvp-even-f2-4-on-manifest` from the latest inspected master `c6cf0aa10965fc16c5df712b8682461411b3a181`; no concurrent master commits were present at branch creation.
- Added a repository-port-driven deletion coordinator. Its durable adapter contract requires `begin_delete` to authorize the actor, transition the document to `DELETING`, increment tenant `acl_version`, and persist/reuse an idempotent operation atomically.
- The coordinator loads exact persisted chunk IDs and object key, rejects missing/empty/duplicate manifests and mismatched tenant/document context, deletes vectors by ID only, delegates CSV table/view + registry removal to one repository transaction, and deletes the exact object only after earlier steps succeed.
- Each completed external step is persisted so retries skip completed work; final `DELETED` is requested only after all required steps succeed. No HTTP delete endpoint or production adapter was wired because F2.1 persistence is not yet available.
- Added fake-adapter tests for exact-ID deletion, CSV identifier use, missing-manifest fail-closed, partial retry, CSV failure ordering, and tenant-context mismatch.
- Unit tests remain **NOT RUN / DEFERRED** by instruction. No lint/type/build validation was available. No destructive cloud/production operations, migrations, workflows or deployments were performed.
- F2.4 remains blocked for end-to-end acceptance until F2.1 durable repository and F3.4 manifest writer are merged and validated.

- Đã tạo branch `feat/rag-mvp-even-f2-4-on-manifest` từ master mới nhất đã kiểm tra `c6cf0aa10965fc16c5df712b8682461411b3a181`; tại thời điểm tạo branch chưa có commit master mới đồng thời.
- Bổ sung deletion coordinator dựa trên repository port. Contract yêu cầu durable adapter phải authorize actor, chuyển document sang `DELETING`, tăng tenant `acl_version`, và tạo/tái sử dụng deletion operation idempotent trong cùng transaction.
- Coordinator đọc chunk ID và object key chính xác từ persistence, từ chối manifest thiếu/rỗng/trùng hoặc tenant/document không khớp, chỉ xóa vector theo ID, giao việc drop CSV table/view + registry cho một transaction của repository, và chỉ xóa đúng object sau khi các bước trước thành công.
- Tiến độ từng external step được lưu bền vững để retry bỏ qua bước đã hoàn tất; chỉ yêu cầu trạng thái `DELETED` sau khi mọi bước bắt buộc thành công. Chưa nối HTTP delete endpoint hay production adapter do F2.1 persistence chưa có.
- Bổ sung fake-adapter tests cho exact-ID deletion, CSV identifier, fail-closed khi thiếu manifest, partial retry, thứ tự khi CSV lỗi và tenant-context mismatch.
- Unit tests vẫn **NOT RUN / DEFERRED** theo yêu cầu. Không có môi trường lint/type/build. Không thao tác destructive cloud/production, không chạy migration, không sửa workflow và không deploy.
- F2.4 vẫn blocked cho nghiệm thu end-to-end đến khi F2.1 durable repository và F3.4 manifest writer được merge/validate.
