# QA-0025 — F3.4 prior-manifest cleanup and atomic ingest completion
# QA-0025 — Cleanup manifest cũ và hoàn tất ingest nguyên tử cho F3.4

- Date / Ngày: 2026-12-22
- Status / Trạng thái: DECIDED — IMPLEMENTATION REQUIRED / ĐÃ QUYẾT ĐỊNH — CẦN TRIỂN KHAI
- Supersedes the open decisions in QA-0023 and QA-0024. / Thay thế các điểm cần quyết định trong QA-0023 và QA-0024.
- Related: QA-0020, QA-0022, ADR-0001, ISSUE-0014, ISSUE-0015, PR #55, PR #56.

## Decision A — enumerate trusted manifests / Quyết định A — liệt kê manifest tin cậy

I1 owns a narrow shared-port extension in `rag-contracts` and `rag-storage`:

- Add immutable `ChunkManifestRecord(tenant_id, doc_id, doc_version_hash, index_version, chunk_ids)`.
- Add `list_chunk_manifests(tenant_id, doc_id) -> tuple[ChunkManifestRecord, ...]`.
- Adapter must use the existing transaction-local tenant RLS connection, constrain both tenant_id and doc_id in SQL, return exact persisted IDs, and never accept caller-supplied IDs for deletion.
- Do not add a second repository or worker-owned SQL.

I2 consumes this method. After the new manifest is durably committed, delete exact IDs from prior manifests for the same tenant/document and same index_version whose doc_version_hash differs from the current version. Exclude the current composite key. Do not use broad Pinecone filter deletion.

**Old-index retention:** retain manifests and vectors for non-current index versions. They are rollback/blue-green assets and must not be deleted by ordinary document re-ingestion. A separate index-retirement operation may clean them only after the tenant active-index pointer has moved and the rollback retention window has explicitly expired.

## Decision B — atomic ingest completion / Quyết định B — hoàn tất ingest nguyên tử

I1 owns a single shared operation:

`complete_ingest(tenant_id, doc_id, event_id, doc_version_hash, index_version, chunk_ids) -> IngestCompletionResult`

It must execute one tenant-scoped PostgreSQL transaction and:

1. Lock/verify the document, exact document_version and ingest_job identified by tenant + doc + event + version; reject missing or mismatched identity.
2. Fail closed if document is DELETING/DELETED or the version/job is no longer eligible for completion.
3. Upsert the exact full manifest under (tenant, doc, version hash, index version).
4. CAS document.status and matching document_versions.status to INDEXED.
5. Set the matching ingest_jobs.status to INDEXED as the terminal success state. This is the canonical terminal value because the shared `IngestStatus` enum contains INDEXED and no separate SUCCEEDED state.
6. Return an idempotent result for replay of the same event/version/index and same manifest; reject conflicting manifest identity or an event bound to another version. All writes roll back together on failure.

The worker calls this only after successful vector upsert, then performs exact-ID cleanup for older document versions in the same index. SQS ack is last, after completion and cleanup succeed. A crash after DB completion but before ack must safely replay. If external cleanup fails, do not ack; retry must re-read persisted manifests and retry exact-ID deletion without reverting INDEXED. No external vector call occurs inside the DB transaction.

## Ownership and acceptance / Phân công và nghiệm thu

- **I1 / PR #55:** own both contract and adapter extensions, implementation, unit/contract/PostgreSQL test source, and package exports. Do not edit ingest-worker code.
- **I2 / PR #56:** own worker integration only: call `complete_ingest`, consume `list_chunk_manifests`, exact-ID cleanup, retry/ack ordering and tests. Do not edit shared protocol, adapter, migration or doc-service.
- I1 publishes exact signatures and a source-level handoff comment on #55. I2 rebases/reapplies its worker-only paths on the updated #55 branch and updates #56 base accordingly; do not merge or retarget to master until the shared package is integrated by an authorized merge.
- F3.4 remains IN PROGRESS until worker consumes both operations and all source acceptance criteria are met. Runtime acceptance remains deferred.

All tests, lint, type-check, builds, migrations, CI, Helm/CDK validation, deployments and cloud operations remain **NOT RUN / DEFERRED**. No schedule/workflow changes, force-push or merge is authorized.
