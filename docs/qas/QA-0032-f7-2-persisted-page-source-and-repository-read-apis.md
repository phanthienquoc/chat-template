# QA-0032 — F7.2 persisted document-page source and repository-backed read APIs
# QA-0032 — Nguồn trang tài liệu đã lưu và API đọc dựa trên repository cho F7.2

- Date / Ngày: 2026-12-24
- Owner / Chủ sở hữu: Solution Architect (decision); Implementer 1 (implementation)
- Task / Công việc: F7.2 / F7.3 downstream dependency, QA-0031 §3–§7
- Severity / Mức độ: HIGH — authoritative content and ACL boundary
- Status / Trạng thái: **PENDING — partial decisions approved; document-page source requires an explicit persistence decision**
- Evidence / Bằng chứng:
  - Canonical storage dependency PR #94 head `e680ce92ceebed496cd99e9bb4cb048459805001` defines `DocumentRepository.get_document(tenant_id, doc_id)`, `can_access(tenant_id, principal_id, doc_id)`, and durable document/ACL snapshots.
  - The same port has no accessible-source listing method, no persisted page-content method, and no CSV schema projection method.
  - At that dependency head, `services/doc-service/rag_doc_service/main.py` constructs `PostgresDocumentRepository` and passes `repository=` to `DocumentService`, while `services/doc-service/rag_doc_service/service.py` constructor does not accept it and continues to keep document/ACL state in process-local dictionaries. This is a source-level composition mismatch.
  - The existing repository contract and current migration evidence do not expose a durable page-content table/record or a typed page-read method. Returning a success-shaped page from in-memory state or guessed vector metadata would violate QA-0031's authoritative persistence requirement.
  - QA-0031 is binding except for the narrow page-source conflict addressed here. No migration or database operation is authorized by this QA.

## 1. Decisions / Besluiten

### 1.1 Document listing and metadata — APPROVED
- Treat `PostgresDocumentRepository` as the sole durable source for document metadata and ACL state. `DocumentService` must accept and use the injected `DocumentRepository`; no in-memory fallback may be used for production or internal MCP reads.
- Add a bounded typed listing method to the shared port and adapter:
  `list_documents(tenant_id: str, *, source_type: SourceType | None = None, limit: int = 500) -> tuple[DocumentSnapshot, ...]`.
- The doc-service listing handler filters the returned tenant-scoped snapshots through a fresh `repository.can_access(tenant_id, principal_id, doc_id)` check for each result. Return at most 500, deterministic order, and set `truncated=true` when the adapter can prove more rows exist; do not infer completeness from a full page without checking one extra row.
- Metadata uses the existing `get_document(tenant_id, doc_id)` followed by a fresh `can_access` check. Missing and unauthorized documents both map to 404. Never serialize `object_key`, storage URLs, ACL membership or internal DB identifiers.

### 1.2 CSV schema — APPROVED WITH BOUNDS
- The canonical source is the tenant-RLS-protected `csv_datasets` registry plus its server-generated masked view. Add a typed repository read operation that accepts only `tenant_id` and `dataset_id`; it must resolve the registry row under transaction-local tenant RLS, perform a fresh principal ACL check, and introspect only the registry-provided generated view identifier.
- The operation returns only the generated view's exposed columns, with bounded `name`, `data_type`, `nullable`, and `masked` metadata. Never inspect or return base-table values, raw PII values, arbitrary caller-supplied identifiers, or the unmasked base-table schema.
- If the current registry/adapter cannot establish the generated-view identity or masking status, fail closed with a typed unavailable/error result; do not guess from column names.

### 1.3 Document page content — PENDING, fail-closed
- No authoritative persisted page-content record or approved page reader is present in the reviewed canonical storage contract. The existing raw PDF object in object storage is not itself a typed, bounded page-content API.
- Until a separately approved page-content source is available, the internal document-page handler must not return fabricated, empty-success, stale in-memory, or guessed vector-search content. It must fail closed with the approved sanitized `UNAVAILABLE` response (503) and must not reveal document existence to an unauthorized principal.
- Do not add a new page table, migration, object format, parser dependency, or cross-service import as part of this task without a separate approved decision. No migration execution is permitted.
- A future page-source decision must specify the canonical persisted source, version binding to `doc_version_hash`, tenant-RLS/ACL enforcement, page-range validation, content bounds/truncation, and exact typed adapter signature.

## 2. Options considered / Các lựa chọn
1. Use process-local DocumentService dictionaries — rejected: not durable, not cross-replica, stale after restart and not authoritative for ACL.
2. Infer page content from semantic vector search — rejected: retrieval is relevance-ranked, not a deterministic page read; may omit or reorder page text.
3. Read and parse raw S3 PDF on every request — deferred: requires an approved parser/OCR dependency, bounded resource policy and version-consistent page semantics not established in current doc-service contract.
4. Add a durable page-content persistence model — deferred pending separate schema/migration authorization; outside current no-migration scope.

## 3. Acceptance criteria / Tiêu chí nghiệm thu
- Production DocumentService uses the injected durable repository; process-local maps are not authoritative.
- Listing and metadata are tenant-scoped and perform fresh per-principal ACL checks; cross-tenant and unauthorized IDs are indistinguishable (404).
- CSV schema is read only from the tenant-authorized generated masked view and never exposes base-table PII.
- Page requests fail closed as 503 until an approved source is implemented; no success-shaped empty response.
- Contract/unit/integration test source covers repository wiring, tenant isolation, ACL revocation, listing truncation, schema masking and page-unavailable behavior.
- All tests, lint, type-check, build, CI and runtime remain **NOT RUN / DEFERRED**. No migration/database/deployment/cloud operation.

## 4. Ownership and handoff / Phân công và bàn giao
- I1 owns shared port + PostgreSQL adapter extensions, DocumentService durable wiring, query-api/doc-service internal routes and tests. Do not edit I2 MCP adapter paths.
- I2 remains paused until SA accepts I1's final DTO/route signatures and exact SHA/path inventory. When released, I2 owns only MCP HTTP backend adapter/tests.
- SA must issue a separate approved page-source QA before the page route may return content.
- Exact future validation commands must be listed in the implementation PR; do not execute them in the current environment.
