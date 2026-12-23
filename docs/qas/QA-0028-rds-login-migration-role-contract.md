# QA-0028 — Canonical PostgreSQL application login role
# QA-0028 — Role đăng nhập ứng dụng PostgreSQL chuẩn

- Date / Ngày: 2026-12-22
- Status / Trạng thái: DECIDED — SOURCE ALIGNMENT REQUIRED / ĐÃ QUYẾT ĐỊNH — CẦN ĐỒNG BỘ SOURCE
- Related: ADR-0001, ISSUE-0018, PR #53, #55.

## Evidence / Bằng chứng

Master migration 001 grants `rag_readonly` to `rag`; local Compose creates `POSTGRES_USER=rag`. PR #53 currently creates the RDS generated login as `rag_app`. PR #55 migration 003 also grants write privileges to `rag`. This is a real cross-environment role mismatch.

## Decision / Quyết định

For this MVP source contract, use **`rag` as the canonical write-capable application login** in local Compose and the RDS generated credential. Keep the constrained `rag_readonly` NOLOGIN role for query-only access. The write-capable `rag` role remains subject to FORCE RLS and every repository transaction must set transaction-local `app.tenant_id`; do not weaken RLS or grant BYPASSRLS.

Change CDK `Credentials.fromGeneratedSecret("rag_app")` to `Credentials.fromGeneratedSecret("rag")`. Keep migration 001 and migration 003 grant targets as `rag`; keep Compose `POSTGRES_USER=rag`. Audit all grants in migrations 001–004 and app secret references.

The generated RDS credential is the configured application DB credential for the current MVP stack, not a separately provisioned bootstrap-only credential. This is a pragmatic MVP boundary, not a claim that the master credential is least-privilege; future hardening may split bootstrap/runtime roles without changing the repository protocol.

## Ownership / Phân công

- I1 owns the shared migration/role contract in PR #55 and audits every grant in migrations 001–004.
- I1 owns CDK username alignment in PR #53.
- No migration execution, CDK synth, tests or cloud operation.

## Acceptance / Nghiệm thu

- CDK generated username, Compose username and migration grant target all equal `rag`.
- `rag_readonly` remains NOLOGIN and is granted to `rag`.
- Write-capable role does not receive BYPASSRLS; FORCE RLS and tenant-local setting remain mandatory.
- No hard-coded credentials; use generated Secrets Manager credential.
- Tests, migration execution, CDK validation and runtime remain NOT RUN / DEFERRED.