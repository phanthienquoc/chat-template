# ISSUE-0015 — F3.4 cannot atomically complete document/version/job state / F3.4 chưa thể hoàn tất trạng thái document/version/job nguyên tử

- **Status / Trạng thái:** Needs SA shared-contract decision / Cần SA quyết định shared contract
- **Severity / Mức độ:** High / Cao
- **Affected task / Task ảnh hưởng:** F3.4 durable chunk manifest
- **Related / Liên quan:** QA-0020, QA-0022, QA-0024, PR #55, PR #56

## Evidence / Bằng chứng

The shared `DocumentRepository` port has separate `put_chunk_manifest` and `transition_status` methods. PR #55's `transition_status` updates only `documents.status`, not the matching `document_versions.status` or `ingest_jobs` state. Each public operation opens its own transaction.

QA-0020 requires the complete manifest and document/version/job state to be updated after vector upsert, before the job is considered indexed. The current API cannot atomically perform that complete transition.

## Current safe behavior / Hành vi an toàn hiện tại

PR #56 writes the manifest before document INDEXED and SQS ack. A failure between manifest persistence and status transition leaves the SQS message unacknowledged; deterministic upsert and manifest replacement make retry safe. The document row is compare-and-set to INDEXED only after the manifest write.

## Impact / Ảnh hưởng

The document row can become INDEXED, but document_version and ingest_job rows are not advanced by the current port. F3.4 lifecycle acceptance is incomplete; no runtime acceptance is claimed.

## Next action / Hành động tiếp theo

SA assigns I1 to publish a tenant-scoped atomic `complete_ingest(...)` repository operation (manifest upsert + document/version/job status transition), or explicitly documents the approved separate version/job transition API and semantics. I2 consumes that shared operation; no duplicate SQL or repository is allowed.

All tests, migrations, lint, type-check, build and runtime remain **NOT RUN / DEFERRED**. No production/cloud operations were performed.