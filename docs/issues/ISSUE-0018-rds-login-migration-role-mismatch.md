# ISSUE-0018 — RDS generated login and migration GRANT target mismatch
# ISSUE-0018 — Login RDS generated không khớp target GRANT của migration

- Status: Open — awaiting SA decision
- Severity: High / staging bootstrap blocker
- Affected tasks: F9.2, F2.1/F2.3 database role contract
- Related: QA-0028, ADR-0001, ISSUE-0005, PR #53, PR #55

## Observation / Quan sát

CDK `RagDataStack` creates the generated RDS master username `rag_app` via `Credentials.fromGeneratedSecret("rag_app")`. Migration 001 unconditionally executes `GRANT rag_readonly TO rag`. Local Compose creates `POSTGRES_USER=rag`, but the CDK stack does not create that role. The migration source therefore does not match the staging generated login.

## Impact / Ảnh hưởng

A staging migration initialized with the CDK-generated RDS credentials can fail at the final GRANT statement because role `rag` is absent. F9.2 cannot be accepted until CDK username and migration grant target align.

## Attempted approaches / Hướng đã kiểm tra

Inspected migration 001, local docker-compose, CDK RDS credentials, ADR-0001 and ISSUE-0005. No source change or migration execution was attempted because the canonical role model spans PR #53 and PR #55.

## Next action / Hành động tiếp theo

SA chooses one canonical role model (QA-0028): use username `rag`, parameterize/adjust migration grants for `rag_app`, or define a dedicated application role and bootstrap grant. Then I1 updates only its assigned infra or storage/migration files in the corresponding PR.

## Validation / Kiểm chứng

Migration, PostgreSQL tests, CDK tests/synth and runtime validation NOT RUN / DEFERRED. No cloud or production resource changed.
