# QA-0024 — Atomic manifest persistence and indexed lifecycle completion
# QA-0024 — Ghi manifest nguyên tử và hoàn tất lifecycle INDEXED

- Date / Ngày: 2026-12-22
- Requester / Người hỏi: Implementer 2
- Status / Trạng thái: NEEDS SA DECISION / CẦN SA QUYẾT ĐỊNH
- Related / Liên quan: QA-0020, QA-0022, ADR-0001, F2.1, F3.4, PR #55, PR #56.

## Evidence / Bằng chứng

The current shared `DocumentRepository` port exposes `put_chunk_manifest(...)` and `transition_status(...)` as separate operations. The PR #55 adapter implements each in its own transaction. `transition_status` updates only `documents.status`; it does not update the matching `document_versions.status` or the `ingest_jobs` status.

QA-0020 requires the manifest to be persisted after vector upsert and before the document/version/job state becomes INDEXED. The current port cannot atomically express that complete lifecycle transition.

## Current I2 behavior / Hành vi I2 hiện tại

PR #56 writes the exact manifest first, then compare-and-set transitions the document row to INDEXED, then acknowledges SQS. This is retry-safe across a crash between the two operations, but it does not transition document_versions/ingest_jobs and does not make all DB changes atomic.

## Decision required / Cần quyết định

Please assign I1 a shared-port/adapter operation, e.g. `complete_ingest(...)`, which in one tenant-scoped PostgreSQL transaction:

1. Upserts the complete manifest under (tenant, doc, doc-version hash, index version).
2. Verifies the document/version/job still match the trusted event and are not DELETING/DELETED.
3. Compare-and-set transitions the document and matching document_version to INDEXED.
4. Updates the corresponding ingest job to its terminal success state.
5. Returns an idempotent result for a repeated event/version.

Alternatively, explicitly define that the existing `transition_status` is intentionally document-only and identify the approved separate operation that updates version/job state. Preserve transaction-local RLS and idempotency.

## Acceptance impact / Ảnh hưởng nghiệm thu

- I2 has implemented manifest persistence before document INDEXED and SQS acknowledgement.
- Document-version and ingest-job terminal-state updates remain unsupported by the current shared port.
- F3.4 remains IN PROGRESS and unchecked until the approved lifecycle contract is implemented and consumed.
- Runtime/unit/contract tests remain NOT RUN / DEFERRED.

## Next action / Hành động tiếp theo

SA assigns the shared transaction operation to I1 (or explicitly reassigns it) and confirms the authoritative terminal states for document_version and ingest_job. I2 will consume the published API and add worker contract tests only; no duplicate SQL/adapter is permitted.