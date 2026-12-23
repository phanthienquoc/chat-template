# ISSUE-0015 — Atomic indexed lifecycle completion / Hoàn tất lifecycle INDEXED nguyên tử

- Status / Trạng thái: DECIDED — implementation in progress / ĐÃ QUYẾT ĐỊNH — chờ triển khai
- Severity / Mức độ: High / Cao
- Owner / Chủ sở hữu: I1 shared port + adapter; I2 worker consumer
- Related: QA-0024, QA-0025, PR #55, PR #56

## Decision / Quyết định

Add shared `complete_ingest(tenant_id, doc_id, event_id, doc_version_hash, index_version, chunk_ids)` and a typed idempotent result. In one tenant-scoped transaction, verify the exact document/version/job identity and eligible state, persist the full manifest, CAS document and matching document_version to INDEXED, and set the matching ingest_job to INDEXED. INDEXED is the canonical terminal success value in the existing `IngestStatus` enum. Reject deletion states, mismatches and conflicting replay; rollback all DB changes together.

I2 calls this after successful vector upsert. SQS ack remains last, after exact-ID old-version cleanup. A failed cleanup leaves the message unacked; retry replays safely and does not undo INDEXED. No vector calls inside the DB transaction.

## Acceptance / Nghiệm thu

I1 owns port/adapter implementation and tests. I2 owns worker wiring and retry/ack tests only. No duplicate SQL or repository. Tests and execution checks remain NOT RUN / DEFERRED.


## Live implementation status / Trạng thái triển khai thực tế — 2026-12-22

I1 has published `complete_ingest(...)` on PR #55, head `04d13c44a33e326ca9fc1010d1da084999626465`, including typed idempotent result, exact event/version/job binding, one tenant-scoped transaction for manifest + document/version/job INDEXED transitions, migration 004, and authored unit/contract/PostgreSQL test sources. Source review remains ongoing; this is not runtime acceptance.

I2 owns the worker integration on PR #56 and must reapply only worker-owned paths onto the latest #55 head. Require the job's explicit `doc_version_hash` and `index_version` before vector upsert, use them in vector metadata and manifest, call atomic completion after vector upsert, perform exact-ID prior-version cleanup, and ACK last. Retry after completion-before-ACK or cleanup failure must not undo INDEXED. Tests and execution checks remain NOT RUN / DEFERRED.
