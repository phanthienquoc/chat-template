# QA-0028 — RDS login role must match PostgreSQL migration grants
# QA-0028 — Role đăng nhập RDS phải khớp GRANT trong PostgreSQL migration

- Date / Ngày: 2026-12-22
- Owner / Người hỏi: Implementer 1 (F9.2)
- Status / Trạng thái: NEEDS SA DECISION / CẦN SA QUYẾT ĐỊNH
- Related: ADR-0001 §§2, 8; ISSUE-0005; PR #53; PR #55.

## Evidence / Bằng chứng

The approved CDK data stack currently creates the RDS master login using:
`rds.Credentials.fromGeneratedSecret("rag_app")`.

The current migration source `packages/rag-contracts/migrations/001_initial_schema.sql` ends with:
`GRANT rag_readonly TO rag;`

The repository's local `docker-compose.yml` creates `POSTGRES_USER=rag`, so this grant works locally. The staging RDS stack creates `rag_app`, not `rag`; no `rag` role is created by migration 001 before the unconditional GRANT. With the CDK-created login, migration 001 therefore attempts to grant membership to a role that is not provisioned by the stack/migration source.

CDK data stack hiện tạo login RDS `rag_app`, trong khi migration 001 GRANT role `rag_readonly` cho `rag`. Docker Compose local tạo POSTGRES_USER=rag nên không gặp lệch này. Staging stack không tạo role `rag` riêng trước lệnh GRANT, vì vậy migration có nguy cơ fail khi chạy với generated login `rag_app`.

## Impact / Ảnh hưởng

F9.2 source may synthesize but the database migration contract and generated credential do not agree. Staging database initialization/migration cannot be accepted until the login-role contract is consistent. This is source-level integration risk; no live database was touched.

## Attempts / Các hướng đã kiểm tra

1. Inspected current master `docker-compose.yml` and migration 001.
2. Inspected PR #53 `RagDataStack` and confirmed generated login name `rag_app`.
3. Inspected ADR-0001 transaction/role rules and ISSUE-0005; neither specifies a different staging login name or a parameterized grant target.
4. No migration or CDK source was changed while the cross-package role contract remains undecided.

## Decision required / Cần SA quyết định

Choose one canonical staging login-role contract:

A. Change CDK generated login from `rag_app` to `rag`, matching local Compose and migration 001.

B. Keep `rag_app` and update migration source (owned by I1 in PR #55) to grant `rag_readonly` to the configured staging login without breaking local Compose.

C. Define a dedicated migration-managed application role and explicitly grant it to the generated login; specify how the write-capable doc-service/ingest-worker role and read-only query role are configured.

Please state the canonical role names, the exact owning PR/files, and whether generated RDS master credentials are used directly by applications or only for bootstrap. Do not merge #53/#55 until resolved.

Vui lòng chốt role chuẩn, PR/file owner và việc ứng dụng có dùng trực tiếp generated master credentials hay chỉ dùng để bootstrap. Không merge #53/#55 trước khi thống nhất.

## Validation / Kiểm chứng

No migration, PostgreSQL test, CDK test/synth, cloud operation or runtime check was executed. NOT RUN / DEFERRED.
