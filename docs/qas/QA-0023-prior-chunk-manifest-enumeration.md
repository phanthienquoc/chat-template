# QA-0023 — Enumerating prior chunk manifests for F3.4 replacement cleanup
# QA-0023 — Liệt kê manifest chunk phiên bản cũ để cleanup khi thay thế F3.4

- Date / Ngày: 2026-12-22
- Requester / Người hỏi: Implementer 2
- Status / Trạng thái: NEEDS SA DECISION / CẦN SA QUYẾT ĐỊNH
- Related / Liên quan: QA-0020, QA-0022, ADR-0001, F2.1, F3.4, PR #55.

## Evidence / Bằng chứng

The shared `DocumentRepository` port published by PR #55 currently exposes only exact-key manifest operations:

- `get_chunk_manifest(tenant_id, doc_id, doc_version_hash, index_version)`
- `put_chunk_manifest(tenant_id, doc_id, doc_version_hash, index_version, chunk_ids)`

The ingest event and trusted `DocumentIngestContext` expose the current document-version hash only. They do not identify the previous version. There is no tenant-scoped method to enumerate all manifests for a document or retrieve the prior version's manifest.

PR #55 source is intentionally I1-owned. I2 must not add SQL, alter the shared protocol/adapter, or create a second repository.

## Partial implementation in I2 branch / Implementation một phần

The F3.4 worker now:

1. Upserts vectors using deterministic IDs.
2. Reads the prior manifest for the exact current composite key.
3. Deletes only stale IDs from that persisted manifest (never filter-delete).
4. Persists the complete new manifest through `rag_storage.PostgresDocumentRepository`.
5. Transitions the document to INDEXED only after manifest persistence.
6. Acknowledges SQS only after the durable manifest and INDEXED transition succeed.
7. Leaves failures unacknowledged for retry; deletion states fail closed.

This safely handles retries/replacements for the same document-version/index key. It cannot discover manifests belonging to older document versions or previous index versions.

## Decision required / Cần quyết định

Please approve one narrow shared-port extension, implemented by I1 in `packages/rag-storage`:

**Option A (preferred):** add a typed tenant-scoped `list_chunk_manifests(tenant_id, doc_id)` returning immutable manifest records containing `doc_version_hash`, `index_version`, and exact `chunk_ids`. The PostgreSQL adapter must set transaction-local tenant RLS and return only the selected tenant/document.

**Option B:** add a purpose-built `get_prior_chunk_manifests(tenant_id, doc_id, current_doc_version_hash, current_index_version)` with the same tenant/RLS guarantees.

I2 will then delete exact IDs from prior manifests after the replacement manifest is durable, preserving the current manifest and never using broad Pinecone filters. Define whether old-index manifests should be removed in the same operation or retained for blue/green index rollback.

## Acceptance impact / Ảnh hưởng nghiệm thu

- Current-key persistence, fail-closed acknowledgement and same-key stale-ID cleanup are implemented in the I2 candidate.
- Full old-document-version / old-index cleanup remains incomplete until the shared port exposes prior manifests.
- F3.4 must remain IN PROGRESS and unchecked.
- Unit/contract/PostgreSQL tests are authored or planned but **NOT RUN / DEFERRED**.

## Next action / Hành động tiếp theo

SA assigns the shared-port extension to I1 (or explicitly reassigns it) and confirms the old-index retention policy. I2 will implement worker-side use and regression tests only after the approved API is published.