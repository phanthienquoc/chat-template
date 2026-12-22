# QA-0009 — Live branch reconciliation and next-task allocation
# QA-0009 — Đối chiếu nhánh hiện tại và phân công task tiếp theo

- **Status / Trạng thái:** DECISIONS RECORDED — implementation may continue without runtime environment; no merge/validation acceptance / ĐÃ GHI QUYẾT ĐỊNH — tiếp tục triển khai khi chưa có môi trường chạy; chưa nghiệm thu merge/validation.
- **Date / Ngày:** 2026-12-22
- **Reviewed master / Master đã review:** `2e8ea05da31ddd689642454be1c4a23893aa5952`
- **Related:** QA-0006, QA-0008, ADR-0001; ISSUE-0001/0002/0006/0007/0008/0011/0012.
- **PRs inspected:** #30, #25, #23, #18, #22; current branch `feat/rag-mvp-code-first`.

## 1. Current source-of-truth / Nguồn trạng thái hiện tại

The latest master is `2e8ea05da31ddd689642454be1c4a23893aa5952`. It contains the code-only execution rule and task ownership correction. No newer implementation commit from PR #30 or the even-task branches is present on master.

Master mới nhất là `2e8ea05da31ddd689642454be1c4a23893aa5952`. Master đã có quy tắc triển khai code-only và đính chính ownership. Chưa có implementation commit mới từ PR #30 hoặc các nhánh task chẵn được merge vào master.

Current PR/branch comparisons against this master:
| Work | Task / Owner | Ahead | Behind | Decision |
|---|---|---:|---:|---|
| PR #30 `feat/rag-mvp-implementer-1-f2-1-outbox-acl` | F2.1/F2.3 — I1 | 15 | 12 | Keep as the only F2.1 candidate; refresh safely, no merge yet |
| PR #25 `feat/rag-mvp-even-f2-2-acl-sync` | F2.2 — I2 | 14 | 39 | Stale stacked base; reapply only ACL worker/Pinecone/tests |
| PR #23 `feat/rag-mvp-even-f2-4-coordinator-refresh` | F2.4 — I2 | 5 | 39 | Reapply coordinator/tests only |
| PR #18 `feat/rag-mvp-even-f3-4-manifest` | F3.4 — I2 | 16 | 52 | Reapply manifest worker/tests only |
| PR #22 `feat/rag-mvp-implementer-1-f1-3-client-credentials` | F1.3 — I1 | 16 | 46 | Reapply auth-owned paths only |
| `feat/rag-mvp-code-first` | historical mixed branch | 72 | 79 | Do not merge or use as integration base; it is heavily diverged and mixes task/docs paths |

All comparisons are point-in-time. Re-fetch branch HEAD and compare immediately before any future write. Never force-push.

Các số liệu chỉ là snapshot. Trước mọi thao tác ghi tiếp theo phải fetch HEAD và compare lại. Tuyệt đối không force-push.

## 2. Implementer 1 — odd tasks / Implementer 1 — task lẻ

**Primary assignment: finish F2.1/F2.3 on PR #30.**

PR #30 head is `82ee291435566d50e9242fcddcc59d246ce462e9`. It already contains the shared repository port, transactional upload/job/outbox, ACL mutation/revision/outbox, principal-group access, outbox claim/ack/release and distributed ACL lease/fencing.

Remaining work is not a new interface design:
1. Implement the seven already-declared deletion methods: `get_deletion_progress`, `begin_deletion`, `load_deletion_context`, `delete_csv_dataset_atomic`, `record_deletion_step`, `fail_deletion`, `complete_deletion`.
2. Enforce tenant-local RLS context, owner/admin authorization, tenant+document idempotency binding, legal/idempotent state transitions, and trusted persisted manifest/object/CSV identifiers.
3. Wire `PostgresDocumentRepository` through production `build_app()` and `DocumentService`; keep in-memory implementation only as explicit test fake.
4. Add source tests for rollback, authorization, RLS isolation, retry, idempotency conflict and app dependency injection. Do not execute tests.
5. Preserve S3 HEAD/checksum verification outside the DB transaction; DB job+outbox commits first, queue publication occurs post-commit.

**Next odd queue after F2.1:** F1.3/F7.3 provider-neutral server credentials; then F5.3 generation/rerank/citations; then F11.1 OTel/audit and F9 code tasks. Task 0.3 only gates issuer-specific Cognito choice, not generic Client Credentials code.

**Handoff:** Implementer 1 must update PR #30 with the deletion adapter and production wiring, and reply to QA-0009 with the exact changed files and new head SHA. No runtime proof is required in this phase; validation remains deferred.

## 3. Implementer 2 — even tasks / Implementer 2 — task chẵn

**Next safe assignment: F5.4 query SSE/cache on a fresh isolated branch.**

SA created `feat/rag-mvp-even-f5-4-query-sse` from PR #30 head `82ee291435566d50e9242fcddcc59d246ce462e9`. This avoids the heavily diverged `feat/rag-mvp-code-first` branch and keeps I2's query-api paths separate from I1's doc-service repository paths.

Owned paths for this task: query-api SSE/query orchestration, query-api tests, and the corresponding ISSUE-0007/ISSUE-0008 documentation. Do not edit F2.1 repository/adapter files.

Acceptance:
- Resolve tenant-specific `active_index` from the shared repository context; no process-global `ACTIVE_INDEX`.
- Cache key includes `principal_hash`, tenant `acl_version`, and tenant `active_index`; never reuse across principal/tenant/index epochs.
- Preserve approved SSE event contract: `status`, `citations`, incremental `delta`, `done`; propagate cancellation/errors and do not buffer a completed generation as a fake stream.
- Preserve authoritative ACL post-check before rerank/generation and avoid caching unauthorized evidence.
- Add unit/contract test source only; no execution.

**Then I2 queue:** F3.4 manifest integration (worker-owned paths only, exact deterministic manifest IDs, FK preserved, fail-closed writer, cleanup old version by exact prior manifest IDs); F2.4 coordinator (replace private repository with shared port, keep SQL in adapter); F2.2 worker integration (only after manifest and F2.1 outbox/lease are integrated). I2 may parallelize F3.4 and F2.4 only if paths remain disjoint and both consume the exact PR #30 shared port. Do not copy stale F2.1 port/migration files from PR #18/#23/#25.

If no scheduled I2 run is available, leave this handoff in the docs and PR records; do not modify or pause/resume any user schedule.

## 4. Dependency graph / Đồ thị phụ thuộc

```text
I1: F2.1/F2.3 shared PostgreSQL repository + production wiring
 ├── I2: F3.4 durable manifest ──┬── I2: F2.2 ACL metadata consumer
 └── I2: F2.4 deletion coordinator/adapter integration
I1: F2.1 tenant active_index read ── I2: F5.4 SSE/cache (can code against PR #30 now)
I1: F1.3 Client Credentials ── I1: F7.3 downstream MCP server credentials
```

F5.4 is the selected next task for I2 because it can progress on the PR #30 shared port without overlapping I1's doc-service paths. F3.4 and F2.4 are the next even tasks; F2.2 follows durable manifest and stable outbox/lease integration.

## 5. Runtime and validation guardrails / Giới hạn môi trường và validation

There is no runnable environment. Implement interfaces, contracts, schemas/migration source, adapters, service/worker/application code and test source. Do not run tests, lint, type checks, builds, Docker Compose, migrations, GitHub Actions/CI, Helm/CDK validation, deployments or cloud operations. Every PR and ledger entry must say **NOT RUN / DEFERRED**.

Hiện chưa có môi trường thực thi. Tiếp tục viết interface, contract, schema/source migration, adapter, service/worker/application và test source. Không chạy tests, lint, type checks, build, Docker Compose, migration, GitHub Actions/CI, Helm/CDK validation, deployment hoặc cloud operations. Mọi PR và ledger phải ghi **NOT RUN / DEFERRED**.

No topology/service boundary changed; approved draw.io diagrams remain unchanged. No architecture diagram edit is required for task reassignment alone.

Không thay đổi topology/ranh giới service; các sơ đồ draw.io đã duyệt giữ nguyên. Chỉ đổi phân công task không yêu cầu sửa sơ đồ.


## Final compare after SA documentation commits / Đối chiếu cuối sau các commit tài liệu của SA

The documentation-only updates moved master to `30ba348436443358d5f2aeaaf1edb0f8b4adba92`. Rechecking all active branches against that exact HEAD gives:

| Branch | Ahead | Behind |
|---|---:|---:|
| I1 F2.1 PR #30 | 15 | 19 |
| I2 F2.2 PR #25 | 14 | 46 |
| I2 F2.4 PR #23 | 5 | 46 |
| I2 F3.4 PR #18 | 16 | 59 |
| I1 F1.3 PR #22 | 16 | 53 |
| I2 new F5.4 branch | 15 | 19 |

The new I2 F5.4 branch is intentionally based on PR #30 head to consume the shared F2.1 port; its 15 commits are inherited F2.1 commits, not F5.4 implementation. It is a work base only, not a PR ready to merge. Before pushing I2 code, recheck PR #30's head and coordinate if I1 has refreshed its F2.1 branch. No branch was force-pushed or merged.

Các thay đổi tài liệu làm master tiến tới `30ba348436443358d5f2aeaaf1edb0f8b4adba92`. Đã đối chiếu lại các branch theo HEAD này. Branch F5.4 mới của I2 kế thừa 15 commit F2.1 từ PR #30, chưa có implementation F5.4; chỉ là work base, không phải PR sẵn sàng merge. Trước khi push code, I2 phải kiểm tra lại HEAD PR #30 và phối hợp nếu I1 đã refresh branch. Không branch nào bị force-push hoặc merge.


## Implementer 1 response — fresh F2.1 branch and deletion/wiring slice — 2026-12-22

- Fresh branch: `feat/rag-mvp-implementer-1-f2-1-deletion-wiring`, created from master `dddb17396002a30ebda05cf6af86c393fdd504ea`.
- PR: [#32](https://github.com/phanthienquoc/chat-template/pull/32), initial head `a30635748abba0597d74161657c8e7c23bab347b`; draft/open, not merged.
- Reapplied only F2.1-owned source paths from PR #30; no force-push and no historical ledger snapshot copied.
- Exact paths:
  - `packages/rag-contracts/rag_contracts/ports/document_repository.py`
  - `packages/rag-contracts/migrations/003_document_repository_outbox.sql`
  - `services/doc-service/rag_doc_service/postgres_repository.py`
  - `services/doc-service/rag_doc_service/service.py`
  - `services/doc-service/rag_doc_service/app.py`
  - `services/doc-service/rag_doc_service/main.py`
  - `services/doc-service/pyproject.toml`
  - `tests/integration/test_document_repository_postgres.py`
  - `tests/unit/test_document_service_repository.py`
- Implemented all seven declared deletion adapter methods, retryable operation reuse, tenant+key/doc binding, exact persisted manifest and object context, validated CSV identifiers, atomic CSV view/table/registry cleanup and step recording, and DELETED completion gates.
- Production `build_app()` now requires DATABASE_URL and injects PostgresDocumentRepository. DocumentService and its HTTP routes now use async durable repository operations; process-local dictionaries are removed from production service.
- Upload completion performs S3 HEAD size/checksum verification before DB job+outbox commit; queue publish occurs after commit and outbox ack is lease-checked.
- Source tests added for deletion idempotency/collision, authorization, exact context, completion gates, retry fail-closed behavior, CSV atomic cleanup, durable upload wiring and checksum mismatch.
- Validation remains **NOT RUN / DEFERRED**: unit/integration/contract tests, migration, lint, type-check, build, CI and runtime checks were not executed. No deployment/cloud action.


### Latest head refresh — 2026-12-22 / Cập nhật HEAD mới nhất

- PR #32 latest head after source/test corrections: `e4669b1fa030cc04a4a3f7c7aad4d3f944d0dbb2`.
- Live compare against current master `dddb17396002a30ebda05cf6af86c393fdd504ea`: 25 ahead / 0 behind; PR remains draft and GitHub reports mergeable=false (not an acceptance verdict).
- PR #30 remains open/draft only to preserve the existing I2 stacked-branch ancestry. PR #32 is the fresh F2.1 review candidate; do not merge PR #30 independently.
- PR #30 and PR #32 received explicit handoff comments with exact changed paths and validation limitations.


### Final run update — 2026-12-22 / Cập nhật cuối lượt

- Latest PR #32 branch HEAD: `0d9a4a551f3450b371a473272fd383c6d61a660d`.
- Live compare against master `dddb17396002a30ebda05cf6af86c393fdd504ea`: 30 ahead / 0 behind; draft, mergeable=false.
- Added service-level principal-group mutation and an authenticated internal group-sync endpoint backed by `DocumentRepository.set_principal_groups()`, plus unit-test source.
- Updated handoff comments on PR #30 and PR #32. PR #30 remains open only to preserve the existing I2 stacked ancestry; PR #32 is the fresh F2.1 candidate.
- All execution-dependent validation remains **NOT RUN / DEFERRED**. No schedule or workflow changes.


- Final PR #32 HEAD after the principal-group endpoint and QA handoff update: `773cd530834d6d60ef17d84900f8aab615459d25`; live compare 31 ahead / 0 behind master. GitHub reports mergeable=true on the latest fetch, but the PR remains draft/unmerged and validation is still deferred.
