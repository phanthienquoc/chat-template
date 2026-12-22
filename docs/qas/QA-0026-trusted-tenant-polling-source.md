# QA-0026 — Trusted tenant source for tenant-scoped ACL outbox polling
# QA-0026 — Nguồn tenant tin cậy cho polling ACL outbox theo tenant

- Date: 2026-12-22
- Status: NEEDS SA DECISION / CẦN SA QUYẾT ĐỊNH
- Related: QA-0001, QA-0006, QA-0011, QA-0025, ISSUE-0016, PR #55, PR #61.

## Evidence / Bằng chứng

The approved shared contract requires claim_outbox(tenant_id, event_type, worker_id, ...) under transaction-local tenant RLS. QA-0011 states that a trusted scheduler supplies tenant_id. The current shared settings contract has no tenant list/provider, and the repository has no tenant enumeration method. An ACL worker cannot safely issue a global unscoped query or trust tenant IDs embedded in outbox payloads.

## Decision requested / Cần quyết định

Please identify the approved trusted tenant-ID source and injection boundary for the ACL consumer:
1. Existing scheduler/job that supplies an allowlisted tenant batch;
2. Deployment-provided allowlisted tenant IDs with rotation/refresh semantics; or
3. A new explicitly approved shared tenant enumeration port/service owned by I1.

I2 will not add cross-tenant SQL or derive tenant IDs from untrusted event payloads. The source-level consumer accepts a TenantIdSource protocol, but production composition remains blocked until its concrete provider is approved.

## Ownership / Phân công

- I2 owns ACL metadata processor, Pinecone metadata updater, outbox consumer and tests.
- I1/SA owns any shared settings, repository, tenant enumeration or scheduler contract.
- I2 consumes the approved provider without adding another repository or ACL authority.

## Validation / Xác minh

Unit/contract/integration tests, lint, type-check and build are NOT RUN / DEFERRED. No migration, CI, deployment or cloud operation was performed.
