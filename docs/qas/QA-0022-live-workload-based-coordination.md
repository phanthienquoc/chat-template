# QA-0022 — Live coordination and workload-based ownership
# QA-0022 — Điều phối hiện tại và phân công theo khối lượng

- Date / Ngày: 2026-12-22
- Status / Trạng thái: ACTIVE COORDINATION DECISION / QUYẾT ĐỊNH ĐIỀU PHỐI ĐANG ÁP DỤNG
- Related: QA-0008, QA-0009, QA-0017, QA-0020, QA-0021; task ledger; PR #47, #49, #50, #51, #52, #53, #54, #55.

## 1. Ownership rule / Quy tắc phân công

There is **no odd/even task-ID ownership rule**. The Solution Architect assigns any task to either implementer based on workload, dependencies, demonstrated expertise, risk, available capacity and file-level conflict avoidance. Historical ledger sections that say "odd" or "even" describe past allocations only; they do not constrain current or future ownership. Rebalance assignments when dependencies or capacity change.

**Không có quy tắc task ID lẻ/chẵn để phân quyền.** Solution Architect giao bất kỳ task nào cho I1 hoặc I2 dựa trên khối lượng, dependency, năng lực đã thể hiện, rủi ro, capacity và tránh xung đột file. Các đoạn ledger lịch sử ghi "lẻ/chẵn" chỉ mô tả phân công cũ, không ràng buộc quyền sở hữu hiện tại/tương lai. SA được đổi phân công khi dependency hoặc capacity thay đổi.

## 2. Repository snapshot / Snapshot repository

Latest master inspected: `7f4941cf862f9695faa8af5090098eb433c50669` (2026-12-22 11:10:25Z). Open PR inventory and exact head refs were inspected. Current comparisons against that master:

| PR | Scope | Ahead / Behind | Status and decision |
|---|---|---:|---|
| #55 | F2.1/F2.3 shared PostgreSQL adapter extraction | 13 / 0 | I1 active; package handoff published, source review still required |
| #54 | F3.4 deterministic manifest DTO/processor | 7 / 0 | I2 active; DTO slice only, ledger snapshot is stale and must not be integrated |
| #52 | F1.3/F7.3/F11.1 auth + observability | 42 / 11 | I1 active; apply QA-0021, remove stale ISSUE-0011 reference/file; use ISSUE-0013 |
| #53 | F9.1/F9.2 network + data CDK | 11 / 11 | I1 active; source-only, gated scopes unchanged |
| #47 | F5.4 streaming/cache | 24 / 11 | I2 active; sole F5.4 target; rebase/reapply only owned source/test paths if needed |
| #49 | F4.3 CSV null semantics | 3 / 11 | I2 independent narrow hardening |
| #50 | F6.3 SQL sequence side-effect guard | 2 / 11 | I2 independent narrow hardening |

Ahead/behind counts are commit-graph comparisons, not validation or mergeability claims. The 11 master-only commits since the shared base are SA documentation commits; preserve master docs during refresh. No PR was merged or force-pushed.

## 3. Explicit assignments and boundaries / Phân công và ranh giới

### Implementer 1 — primary ownership

1. **F2.1/F2.3 — PR #55 (highest dependency priority).** Complete source review of the 28-method port/adapter parity, transaction-local RLS, outbox event-type filter, ACL lease/fencing, deletion replay/authorization guards, package dependency boundary and production doc-service injection. Own only `packages/rag-storage/**`, shared contract/migration paths, root workspace and doc-service wiring/tests. Do not change I2 ingest-worker manifest code.
2. **F1.3/F7.3/F11.1 — PR #52.** Apply QA-0021: separate inbound Cognito user issuer/JWKS from resource-capable service M2M issuer/JWKS; exact service issuer, query-api audience, allowed client actor and canonical `rag:query`; preserve the separate RS256 delegated identity assertion, replay protection and audit wrapper. Remove the PR's stale `docs/issues/ISSUE-0011-cognito-m2m-resource-audience.md` (master ISSUE-0011 is deletion cascade); reference ISSUE-0013 instead. Own auth provider/verifier, MCP auth/audit host integration and associated tests. Do not edit I2 MCP capability backend or F5.4 paths.
3. **F9.1/F9.2 — PR #53.** Continue only isolated network/data CDK source and authored assertions. Keep EKS/task 0.5, Cognito app-client provisioning, Route53/ACM/domain and F9.6 excluded. Do not run CDK synth/tests or cloud operations.

### Implementer 2 — primary ownership

1. **F5.4 — PR #47 (independent primary stream).** Continue typed provider streaming, semantic/analytical answer deltas, SSE terminal/error semantics, cancellation, lazy quota behavior and tenant/principal/ACL/index cache isolation. Keep `generate()` compatibility. Own query-api/provider/cache paths and tests only; no I1 auth or storage adapter edits.
2. **F3.4 — PR #54 DTO slice, then fresh dependent branch.** I1 has now published the shared package path in PR #55: `rag_storage.PostgresDocumentRepository.from_dsn(dsn)`. Rebase/reapply the five DTO/processor/test paths from #54 onto a branch based on #55's head `b76719ed75` (or a later explicitly handed-off #55 head). Add only ingest-worker workspace dependency and worker construction/wiring. Persist the exact manifest after vector upsert and before INDEXED; read the prior manifest and delete only its exact IDs after replacement succeeds; retain version FK and fail-closed acknowledgement. Do not copy SQL, migration, root workspace, doc-service or repository protocol files. Drop the stale task-ledger change from #54.
3. **F2.2/F2.4** remain next dependency-bound tasks, not concurrent edits to I1's adapter. F2.2 consumes event-type-specific outbox plus DB lease/fencing and re-reads latest ACL on stale lease/revision. F2.4 consumes the shared DocumentRepository and durable F3.4 manifest; no private repository or SQL.
4. **Independent hardening:** PR #49 F4.3 and #50 F6.3 may proceed in their isolated loader/SQL-guard paths without delaying the two primary streams.

## 4. Dependency and acceptance gates / Dependency và nghiệm thu

- #55 shared package source handoff → #54 F3.4 persistence integration. The PR remains Draft/unmerged; the handoff is source-level only. I2 may author against the exact published package API but must preserve the dependency edge and must not duplicate adapter code.
- F3.4 durable manifest → F2.2 manifest-scoped ACL synchronization and F2.4 deletion cleanup.
- F2.1 shared repository/outbox lease contract → F2.2 and F2.4.
- I1 downstream auth port → I2 F7.2 concrete MCP backend; F7.3 is not end-to-end complete until backend consumption exists.
- Source acceptance requires reviewable code, typed contracts, tests authored and file ownership respected. Runtime acceptance remains deferred.

## 5. Environment and safety / Môi trường và an toàn

There is no runnable environment. Do not run tests, lint, type checks, builds, migrations, GitHub Actions/CI, Helm/CDK validation, deployment or cloud operations. All such checks remain **NOT RUN / DEFERRED**. No schedule/workflow changes, no force-push, and no PR merge are authorized by this QA.

Hiện chưa có môi trường chạy. Không chạy tests, lint, type checks, builds, migrations, GitHub Actions/CI, Helm/CDK validation, deployment hoặc cloud operations. Tất cả vẫn **NOT RUN / DEFERRED**. QA này không cho phép đổi schedule/workflow, force-push hoặc merge PR.
