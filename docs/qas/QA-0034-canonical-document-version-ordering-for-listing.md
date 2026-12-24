# QA-0034 — Canonical document-version ordering source for bounded listing
# QA-0034 — Nguồn thứ tự phiên bản tài liệu chuẩn cho listing có giới hạn

- Date / Ngày: 2026-12-24
- Owner / Chủ sở hữu: Solution Architect (decision); Implementer 1 (implementation)
- Related decisions / Quyết định liên quan: QA-0032 §1.1, QA-0033, ADR-0001
- Severity / Mức độ: HIGH — deterministic latest-version selection and tenant-safe listing
- Status / Trạng thái: **APPROVED — additive current-version pointer migration authorized by SA on 2026-12-24**

## 1. Evidence / Bằng chứng

The canonical schema is present at `packages/rag-contracts/migrations/001_initial_schema.sql` on master and on the exact shared-storage dependency head used by PR #104 (#94 head `e680ce92ceebed496cd99e9bb4cb048459805001`).

The schema defines:

- `documents(tenant_id, doc_id, ...)` with no current-version pointer.
- `document_versions(tenant_id, doc_id, doc_version_hash, object_key, size_bytes, status, created_at)`, keyed by tenant/document/hash, with no monotonic version sequence.
- `DocumentSnapshot` exposes `doc_version_hash`, but neither it nor `DocumentCreate` declares an authoritative sequence/current-version field.
- `PostgresDocumentRepository.get_document()` currently selects a version using `ORDER BY v.created_at DESC LIMIT 1`. The schema does not define `created_at` as an authoritative version-ordering field.

Therefore, no existing canonical pointer or sequence is present. Timestamp, insertion order and opaque hash ordering are not approved substitutes.

## 2. SA decision / Quyết định của SA — APPROVED

**Approve a narrow additive durable current-version pointer. Do not add a synthetic version sequence.**

I1 is authorized to author a new additive migration source under `packages/rag-contracts/migrations/` (next unused migration number; do not overwrite existing migrations) with the following contract:

1. Add nullable `documents.current_version_hash text`.
2. Add a composite foreign key from `(tenant_id, doc_id, current_version_hash)` to `document_versions(tenant_id, doc_id, doc_version_hash)`, using a deferrable constraint so a version insert and pointer update can occur in one transaction.
3. Backfill automatically **only** documents with exactly one version. Do not infer a current version for documents with multiple versions from `created_at`, insertion order, or `doc_version_hash`. Leave ambiguous legacy rows with a NULL pointer until an authoritative mapping is supplied.
4. All new-version writes must serialize per logical document by locking the `documents` row (`SELECT ... FOR UPDATE`), insert the immutable version row, update `current_version_hash` to that exact inserted hash, and commit both changes atomically. Update every existing version-writing path; do not permit a successful version write that leaves the pointer unchanged or NULL.
5. All authoritative latest-version reads, including `get_document()` and `list_documents()`, must join by `v.doc_version_hash = d.current_version_hash`. Remove `ORDER BY v.created_at DESC` as a version-selection rule. `created_at` remains ordinary audit metadata only.
6. If a legacy document has a NULL pointer, repository reads must raise a typed consistency/unavailable error. Do not silently omit it, select an arbitrary version, or translate this data-integrity condition into a not-found result. The service boundary returns a sanitized 503 until an operator supplies the authoritative mapping for that document.
7. Keep the pointer tenant/document-scoped; preserve FORCE RLS, transaction-local `app.tenant_id`, existing composite identity and tenant-local transaction boundaries. Do not expose the pointer as a caller-controlled MCP/API field.

The pointer is the canonical current-version source. A monotonic sequence is unnecessary for this listing contract because the repository needs the current version, not a historical ordering of all versions.

## 3. Migration/backfill boundary / Ranh giới migration và backfill

- Migration source authoring is authorized; **executing** migrations, database operations, deployment and cloud operations remain prohibited by the current environment guardrail.
- Single-version legacy documents can be backfilled deterministically to their sole version.
- For each legacy document with multiple version rows, an operator must supply an explicit `(tenant_id, doc_id, current_version_hash)` mapping from the authoritative upstream document/version record before that document can be served through latest-version reads. No operator mapping is currently available in this repository evidence.
- Until mapped, reads for an affected document fail closed with sanitized 503. Do not silently hide the document from bounded listing.
- I1 must document the exact future operator backfill procedure/SQL as a deferred handoff, but must not execute it.

## 4. Implementation boundary / Ranh giới triển khai

- I1 owns the migration source, shared repository port/adapter, DocumentService wiring and tests, within the existing F7.2 dependency branch and I1-owned paths.
- I1 implements the already-approved QA-0033 `DocumentListing(documents, truncated)` contract: validate `1 <= limit <= 500`, read at most `limit + 1` tenant-scoped candidates in one tenant-local RLS transaction, return at most `limit`, derive `truncated` only from the extra candidate, and order final documents by `doc_id ASC`.
- Preserve fresh per-principal `can_access` checks in doc-service. The truncation flag retains QA-0033's candidate-enumeration meaning; it does not assert that another candidate is ACL-accessible.
- No second repository, mutable side-channel, second count query, timestamp/hash ordering, or unrelated schema change.

## 5. Acceptance criteria / Tiêu chí chấp nhận

- Migration is additive, uniquely numbered and preserves existing migrations.
- Single-version legacy rows receive their sole version pointer; multi-version legacy rows remain explicitly unresolved, never guessed.
- Composite FK prevents pointers to another tenant/document or a nonexistent version.
- Version creation locks the logical document and atomically inserts the version and updates the pointer; concurrent writes cannot leave a pointer referring to an uncommitted/nonexistent row.
- `get_document()` and `list_documents()` use the pointer and fail closed on unresolved legacy rows.
- Tests are authored for single-version backfill, ambiguous legacy rows, invalid cross-document pointer, pointer rollback, concurrent version writers, latest-version selection independent of timestamps/hash lexical order, limit boundaries, truncation, deterministic `doc_id` ordering and tenant isolation.
- All execution-dependent checks remain **NOT RUN / DEFERRED**.

## 6. Handoff / Bàn giao

I1 may proceed immediately with the approved additive migration source and repository implementation; the prior architectural blocker is resolved. The only external/operator prerequisite is an authoritative current-version mapping for pre-existing multi-version documents before migration rollout/runtime acceptance. I1 must publish the exact migration path, changed-path inventory, updated port signatures, future migration/backfill commands and final SHA. I2 remains paused until SA accepts I1's complete F7.2 dependency handoff; this decision does not release the MCP adapter.

**Future validation commands (NOT RUN / DEFERRED):**
```bash
uv run pytest tests/unit/test_document_service_repository.py tests/integration/test_document_repository_postgres.py
uv run pytest tests/contracts/test_document_repository_manifest_contract.py
uv run pytest services/query-api/tests services/doc-service/tests
uv run --all-packages ruff check .
uv run --all-packages mypy packages services jobs
```

No migration, database, CI/workflow, deployment, production or cloud operation was run or authorized by this QA.
