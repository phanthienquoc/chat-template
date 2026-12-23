# QA-0008 — Code-only implementation coordination and ownership clarification
# QA-0008 — Điều phối triển khai chỉ bằng interface và code, làm rõ phân công

- **Status / Trạng thái:** DECISIONS RECORDED — both implementers may proceed with code/interface work; runtime validation remains NOT RUN / DEFERRED / ĐÃ GHI QUYẾT ĐỊNH — cả hai implementer được tiếp tục interface/code; runtime validation vẫn CHƯA CHẠY / HOÃN.
- **Date / Ngày:** 2026-12-22
- **Reviewed master / Master đã review:** `48c69d4686b3deca70a54870982b8bb9a1634ee3`
- **Primary implementation PR / PR implementation chính:** [PR #30](https://github.com/phanthienquoc/chat-template/pull/30), head `82ee291435566d50e9242fcddcc59d246ce462e9`, 15 ahead / 0 behind master at review, draft/open, GitHub mergeable=true (not an acceptance signal).
- **Related:** F2.1–F2.4, F3.4, F5.3–F5.4, F7.2–F7.3, F9, F11.1; ISSUE-0001/0002/0006/0007/0008/0011/0012; QA-0001/0006/0007; ADR-0001.

## 1. Operating decision: no runnable environment / Quyết định vận hành: chưa có môi trường chạy

The user confirmed that no execution environment is currently available. This is a validation constraint, not an implementation blocker. Both implementers must continue by authoring interfaces, contracts, schemas/migration source, production code, adapters, fakes and test source.

Người dùng xác nhận hiện chưa có môi trường thực thi. Đây là giới hạn validation, không phải blocker triển khai. Cả hai implementer phải tiếp tục viết interface, contract, schema/source migration, production code, adapter, fake và test source.

**Allowed / Được phép**
- Inspect current repository refs and source; update owned interface/contract/code paths.
- Author additive SQL migration files without executing them.
- Add/update unit, contract and integration test source and fixtures without executing tests.
- Use fakes/stubs and static source reasoning to implement behavior.

**Not allowed until the user provides an environment / Không được thực hiện cho đến khi người dùng cung cấp môi trường**
- Run unit/contract/integration tests, lint, type-check, builds, Docker Compose, database migrations, Helm/CDK validation, GitHub Actions/CI, deployments or cloud operations.
- Claim any test, migration or runtime behavior passed.
- Stop implementation merely because a test cannot currently be executed.

Every PR and issue must record validation as **NOT RUN / DEFERRED**. Authored test source is not passing evidence.

Mọi PR/issue phải ghi validation **NOT RUN / DEFERRED**. Test source đã viết không phải bằng chứng đã pass.

## 2. Current F2.1 evidence / Bằng chứng F2.1 hiện tại

PR #30 is the only current F2.1 implementation candidate. PR #29 is closed/superseded; PR #27/#26 are historical contract branches and must not be merged independently.

PR #30 là candidate implementation F2.1 hiện tại. PR #29 đã đóng/thay thế; PR #27/#26 là branch contract lịch sử, không merge độc lập.

The shared port `packages/rag-contracts/rag_contracts/ports/document_repository.py` already declares the deletion API:
- `get_deletion_progress`
- `begin_deletion`
- `load_deletion_context`
- `delete_csv_dataset_atomic`
- `record_deletion_step`
- `fail_deletion`
- `complete_deletion`

The PR #30 PostgreSQL adapter currently implements the document/version, upload/outbox, ACL/group, manifest, outbox lease and ACL-sync lease methods, but **does not yet implement the seven deletion methods above**. The production `main.py` still constructs `DocumentService` without a repository, and `DocumentService` still owns in-memory dictionaries. This is directly confirmed from PR #30 branch source.

Shared port `packages/rag-contracts/rag_contracts/ports/document_repository.py` đã khai báo API deletion ở trên. PostgreSQL adapter PR #30 đã implement document/version, upload/outbox, ACL/group, manifest, outbox lease và ACL-sync lease, nhưng **chưa implement bảy method deletion**. Production `main.py` vẫn khởi tạo `DocumentService` không có repository và service còn dictionary in-memory. Đã xác nhận trực tiếp trên source branch PR #30.

### Implementer 1 — odd task IDs / Implementer 1 — task lẻ

**Priority A — continue PR #30 / Ưu tiên A — tiếp tục PR #30**
1. Implement the seven deletion methods already declared by the shared port. Keep all operations tenant-scoped with transaction-local `app.tenant_id` and FORCE RLS.
2. `begin_deletion` must atomically authorize owner/admin, set document DELETING, increment tenant `acl_version`, and create/reuse the durable operation. A tenant-scoped idempotency key is bound to one doc_id; same key + different doc_id must conflict.
3. `load_deletion_context` must load exact document version, object key, persisted manifest IDs and server-owned CSV dataset/table/view identity. Caller-supplied IDs are never trusted. Missing/incomplete manifest fails closed.
4. `delete_csv_dataset_atomic` must drop only validated server-generated identifiers, remove the registry row and persist the CSV step in one transaction. `record_deletion_step`, `fail_deletion`, `complete_deletion` must be idempotent and enforce legal state transitions; DELETED is allowed only when every required source-specific step is complete.
5. Wire `PostgresDocumentRepository` into production `build_app()` and refactor `DocumentService` to use the shared port for durable document/version/ACL/job/status operations. Keep in-memory implementation only as an explicit test fake/adapter. Preserve S3 HEAD/checksum verification outside the DB transaction; PostgreSQL job+outbox commit precedes SQS publish.
6. Add test source for rollback, idempotency collision, owner/admin authorization, RLS tenant isolation, retryable step failure and production dependency injection. Do not run it.

**Priority B — independent odd tasks / Ưu tiên B — task lẻ độc lập**
- F1.3/F7.3: refresh only auth-owned files from PR #22 onto current master; wire server-owned Client Credentials calls to query-api/doc-service using distinct `QUERY_API_RESOURCE_URL`. Never forward the user's MCP bearer token. Task 0.3 blocks only issuer-specific Cognito selection, not provider-neutral code.
- F9.1/F9.2/F9.5/F9.6 and F9.3: author CDK/Helm code and assertions/render fixtures as source. Keep EKS construct choice isolated behind task 0.5; continue network/data/observability that does not depend on it. No CDK/Helm command execution.
- F11.1: add SDK/exporter and complete audit call sites using the existing W3C context; never log raw SQL, prompts, content, tokens or secrets.

### Implementer 2 — even task IDs / Implementer 2 — task chẵn

**Priority A — rebase by reapplying owned files onto PR #30 / Ưu tiên A — apply lại file sở hữu lên PR #30**
1. F2.2: current PR #25 is stacked on the superseded port-only branch and is 14 ahead / 27 behind master. Create a fresh branch based on PR #30 head and reapply only F2.2-owned Pinecone/worker/test/ISSUE-0012 files. Do not copy the stale shared port, migration, F2.1 tests or ledger.
2. Use the now-implemented F2.1 `update_acl`, outbox claim/ack/release and ACL lease/fencing methods. Keep the per-tenant/document lease, validate owner/token/expiry before each batch, re-read revision and lease after each batch, never ack stale events, and reconcile from latest authoritative ACL. Process-local `asyncio.Lock` may remain only as an optimization, not a correctness boundary. Follow QA-0006; Pinecone has no atomic fencing/CAS.
3. F3.4: reapply only manifest worker integration and test source from PR #18 onto a fresh branch based on PR #30. Use the shared `DocumentRepository.put_chunk_manifest` contract; do not add a parallel repository port. Preserve the document-version FK, deterministic full manifest identity, fail-closed missing writer and INDEXED-after-manifest rule. Implement old-version cleanup by exact prior-manifest IDs only; never broad namespace/filter deletion.
4. F2.4: refresh PR #23 coordinator/test files and replace its private `DeletionRepository` with the shared `DocumentRepository` port. Map begin/context/CSV cleanup/step/failure/completion to `begin_deletion`, `load_deletion_context`, `delete_csv_dataset_atomic`, `record_deletion_step`, `fail_deletion`, `complete_deletion` and `get_deletion_progress`. Keep SQL in the adapter; coordinator uses fakes and exact persisted identifiers. End-to-end acceptance still waits for I1's adapter/wiring and F3.4.
5. Add/update test source for stale events, lease loss, revision changes mid-batch, manifest retry, old-version cleanup, deletion partial failure and idempotent replay. Do not run it.

**Priority B — other even tasks / Ưu tiên B — task chẵn khác**
- F5.4: own the SSE `/v1/query` and cache integration. Resolve tenant active_index from the shared repository context; cache key must include principal_hash, tenant acl_version and active_index. Incremental provider streaming is part of this SSE implementation if needed; preserve `generate()` compatibility and the approved status/citations/delta/done contract.
- Continue any incomplete even-task code (F7.2, F8.2, F10.2, F11.2) only after inspecting current master; do not duplicate already-present implementation. Validation remains deferred.

## 3. Task-ID ownership correction / Đính chính phân công task

The approved plan §2.2 is authoritative: ownership is based on the final numeric component of the task ID (odd → Implementer 1, even → Implementer 2).

Plan được duyệt §2.2 là nguồn chuẩn: phân công theo chữ số cuối của task ID (lẻ → Implementer 1, chẵn → Implementer 2).

- F5.3 is **rerank + grounded prompt + generate + citations**, owned by Implementer 1.
- F5.4 is **SSE /v1/query + cache key**, owned by Implementer 2.
- ISSUE-0008's incremental streaming work belongs under F5.4, not F5.3. ISSUE-0007's query-side tenant active-index/cache integration also belongs to Implementer 2; Implementer 1 owns only the F2.1 repository methods that persist/read the tenant pointer.

F5.3 là rerank + grounded prompt + generate + citation, thuộc Implementer 1. F5.4 là SSE /v1/query + cache key, thuộc Implementer 2. Streaming trong ISSUE-0008 thuộc F5.4, không phải F5.3. Query-side active-index/cache trong ISSUE-0007 thuộc Implementer 2; Implementer 1 chỉ sở hữu repository F2.1 để lưu/đọc con trỏ tenant.

## 4. PR/branch status at review / Trạng thái PR/branch tại lúc review

| PR | Task | Base / dependency | Compare to master | Direction |
|---|---|---|---:|---|
| #30 | F2.1 | master | 15 ahead / 0 behind | I1 continue here; draft, mergeable=true is not acceptance |
| #25 | F2.2 | superseded F2.1 port branch | 14 ahead / 27 behind | I2 reapply only owned files onto PR #30 |
| #23 | F2.4 | master | 5 ahead / 27 behind | I2 reapply coordinator/tests onto PR #30 |
| #18 | F3.4 | master | 16 ahead / 40 behind | I2 reapply manifest files onto PR #30 |
| #22 | F1.3 | master | 16 ahead / 34 behind | I1 refresh auth-owned files only |

These are point-in-time comparisons against master `48c69d4`; recheck latest refs before every write. Never force-push or overwrite concurrent work. Keep PRs draft and unmerged.

Đây là số liệu tại thời điểm đối chiếu với master `48c69d4`; kiểm tra lại ref trước mỗi lần ghi. Không force-push hoặc ghi đè công việc song song. Giữ PR draft, chưa merge.

## 5. Diagram and external dependency status / Trạng thái sơ đồ và dependency bên ngoài

No topology or service-boundary change is introduced by this coordination decision; the three approved draw.io diagrams remain unchanged. No diagram edit is required merely to restate ownership.

Quyết định điều phối này không thay đổi topology hoặc ranh giới service; ba sơ đồ draw.io được duyệt giữ nguyên. Không cần sửa sơ đồ chỉ để nhắc lại phân công.

Task 0.3 (Cognito RFC 8707/resource/audience behavior) and 0.5 (EKS CDK construct compatibility) remain operator/toolchain dependencies only for provider-specific selection. They do not block generic interface/code work or unrelated CDK stacks. Do not guess production issuer, credentials or EKS construct.

Task 0.3 (Cognito RFC 8707/resource/audience) và 0.5 (tương thích EKS CDK construct) chỉ là dependency cho lựa chọn provider/construct cụ thể. Chúng không chặn interface/code chung hoặc CDK stack độc lập. Không tự đoán issuer, credential production hoặc EKS construct.

## 6. Validation / Kiểm chứng

- Unit/contract/integration tests: **NOT RUN / DEFERRED**.
- Lint/type-check/build: **NOT RUN / DEFERRED**.
- SQL migration execution, Docker Compose, Helm/CDK validation, GitHub Actions/CI, deployment/cloud operations: **NOT RUN / DEFERRED**.
- No PR merged; no workflow enabled/disabled or modified; no schedule cadence changed.

- Unit/contract/integration tests: **CHƯA CHẠY / HOÃN**.
- Lint/type-check/build: **CHƯA CHẠY / HOÃN**.
- Chạy migration SQL, Docker Compose, Helm/CDK validation, GitHub Actions/CI, deployment/cloud operations: **CHƯA CHẠY / HOÃN**.
- Không merge PR; không bật/tắt/sửa workflow; không thay đổi cadence lịch.


## Live branch comparison refresh after SA documentation commits — 2026-12-22 / So sánh branch mới sau các commit tài liệu SA

After the QA/issue/ADR/ledger commits, master advanced to `6eb0b132d2bb6b2e1ac7eaa4a2e1eb89dbfbc1e4`. Live compare against this master now reports:

| PR | Task | Ahead / Behind | Mergeability at last PR fetch |
|---|---|---:|---|
| #30 | F2.1 | 15 / 10 | false |
| #25 | F2.2 | 14 / 37 | true, but based on superseded F2.1 branch |
| #23 | F2.4 | 5 / 37 | false |
| #18 | F3.4 | 16 / 50 | false |
| #22 | F1.3 | 16 / 44 | false |

These behind counts are mostly the SA documentation commits; the branch merge base remains the older refs listed in §4. Implementers must refresh/reapply owned code onto current master/PR #30 before additional commits. PR #30 remains the active F2.1 candidate but is now diverged from current master; do not merge based on the earlier mergeable=true snapshot. Never force-push.

Sau các commit QA/issue/ADR/ledger, master đã tiến tới `6eb0b132d2bb6b2e1ac7eaa4a2e1eb89dbfbc1e4`. Compare live với master hiện tại: PR #30 ahead 15/behind 10; #25 14/37; #23 5/37; #18 16/50; #22 16/44. Số behind phần lớn là các commit tài liệu SA; merge-base vẫn là ref cũ ở §4. Implementer phải refresh/apply lại đúng code sở hữu lên master/PR #30 trước khi commit tiếp. PR #30 vẫn là candidate F2.1 nhưng hiện đã diverged; không merge dựa vào snapshot mergeable=true trước đó. Không force-push.
