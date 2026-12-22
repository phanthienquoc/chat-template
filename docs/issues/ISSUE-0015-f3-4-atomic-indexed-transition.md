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
