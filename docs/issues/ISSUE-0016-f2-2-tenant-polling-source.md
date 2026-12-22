# ISSUE-0016 — F2.2 trusted tenant polling source / F2.2 thiếu nguồn tenant tin cậy cho polling

- Status: Needs SA integration decision / Cần SA quyết định tích hợp
- Affected task: F2.2 ACL metadata sync consumer
- Related: QA-0001, QA-0006, QA-0011, QA-0025, PR #55, PR #61

## Evidence / Bằng chứng

The shared DocumentRepository.claim_outbox contract is deliberately tenant-scoped and requires tenant_id, event_type and worker_id. QA-0011 says a trusted scheduler supplies tenant IDs. The current Settings contract and repository source expose no tenant-ID scheduler/provider, and no tenant enumeration port is available to the worker. F2.2 must not discover tenants from untrusted outbox payloads or add an unscoped cross-tenant SQL query.

## Safe source implementation / Triển khai source an toàn

The F2.2 candidate introduces AclOutboxConsumer.run_once(tenant_ids) and a TenantIdSource protocol. It claims only document.acl.sync.requested, verifies returned tenant and outbox owner, releases failed events, and marks delivered only after lease-guarded exact-manifest sync succeeds. It does not invent a tenant enumeration implementation or alter shared repository/settings ownership.

## Impact / Ảnh hưởng

ACL processor and consumer source can be authored and tested against the approved shared port, but production composition cannot start polling until a trusted tenant-ID source is identified and injected. F2.2 remains incomplete and unchecked.

## Next action / Hành động tiếp theo

SA to identify the authoritative tenant scheduler/source and its ownership/injection boundary (existing scheduler, deployment-provided allowlisted tenant IDs, or an approved shared tenant-list API). I2 will wire TenantIdSource only after that decision. No unscoped tenant listing or new repository abstraction is permitted.

All tests and validation remain NOT RUN / DEFERRED. No migration, CI, deployment or cloud operation was performed.
