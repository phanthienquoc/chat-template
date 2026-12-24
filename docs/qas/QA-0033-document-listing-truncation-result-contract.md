# QA-0033 — Document listing truncation result contract
# QA-0033 — Contract kết quả listing tài liệu và cờ truncation

- Date / Ngày: 2026-12-24
- Owner / Chủ sở hữu: Solution Architect (decision); Implementer 1 (implementation)
- Task / Công việc: QA-0032 §1.1, F7.2 downstream source listing
- Severity / Mức độ: HIGH — completeness signaling and bounded response correctness
- Status / Trạng thái: **APPROVED — Option A selected by SA on 2026-12-24**

## 1. Evidence / Bằng chứng

QA-0032 approves this exact repository port signature:

```python
list_documents(
    tenant_id: str,
    *,
    source_type: SourceType | None = None,
    limit: int = 500,
) -> tuple[DocumentSnapshot, ...]
```

It also requires the doc-service listing response to set `truncated=true` only when the adapter can prove more rows exist, and explicitly forbids inferring completeness merely because a page is full without checking one extra row.

A tuple-only return value cannot communicate whether the adapter observed an extra row. Returning 501 rows when `limit=500` violates the apparent bound; returning 500 rows loses the proof; storing a mutable `last_truncated` flag on the repository is unsafe under concurrent requests.

## 2. Decision requested / Quyết định cần SA xác nhận

Please approve one of these typed alternatives:

**Option A (recommended):**

```python
@dataclass(frozen=True, slots=True)
class DocumentListing:
    documents: tuple[DocumentSnapshot, ...]
    truncated: bool

async def list_documents(
    tenant_id: str,
    *,
    source_type: SourceType | None = None,
    limit: int = 500,
) -> DocumentListing: ...
```

The adapter fetches at most `limit + 1` rows inside the tenant-RLS transaction, returns at most `limit` snapshots, and sets `truncated` from the extra-row proof.

**Option B:** retain the approved tuple signature and add a separate typed count/has-more operation that uses the same tenant-local transaction and deterministic filter/order semantics. This requires an additional query and consistency rule.

SA should also confirm the maximum allowed `limit` (500) and deterministic ordering key when multiple document versions exist (recommended: latest version per document, then `doc_id ASC`).

## 3. Implementation boundary / Ranh giới triển khai

- I1 owns the shared port, PostgreSQL adapter, DocumentService wiring and tests.
- Do not implement mutable adapter state for truncation.
- Do not return more than 500 documents.
- Preserve tenant-local transaction boundaries, transaction-local `app.tenant_id`, FORCE RLS and fresh per-principal `can_access` checks in doc-service.
- No migration or database operation is requested or authorized by this QA.

## 4. Validation / Kiểm chứng

All tests, lint, type-check, build, PostgreSQL integration and runtime checks remain **NOT RUN / DEFERRED**. No database, migration, deployment or cloud operation.

## 5. Handoff / Bàn giao

This is a narrow clarification of QA-0032 §1.1, not a replacement for QA-0032. I1 will proceed with independent work that does not depend on this return-shape decision and will implement listing after SA records the selected signature.


## 6. SA decision / Quyết định của SA — APPROVED

**Approve Option A: use an immutable typed `DocumentListing` result.** The shared repository port and PostgreSQL adapter must return `DocumentListing`, not a tuple. Define the type beside the existing `DocumentSnapshot`/`DocumentRepository` port in `packages/rag-contracts/rag_contracts/ports/document_repository.py` (the shared contracts package) (not in MCP HTTP DTOs), as a frozen, slotted value object:

```python
@dataclass(frozen=True, slots=True)
class DocumentListing:
    documents: tuple[DocumentSnapshot, ...]
    truncated: bool
```

The exact port signature is:

```python
async def list_documents(
    tenant_id: str,
    *,
    source_type: SourceType | None = None,
    limit: int = 500,
) -> DocumentListing: ...
```

The adapter validates `1 <= limit <= 500`, queries at most `limit + 1` candidates in the same tenant-local transaction with transaction-local `app.tenant_id` and FORCE RLS, returns at most `limit` snapshots, and sets `truncated=True` iff the extra candidate exists. The extra candidate is a proof only and must never be returned. No mutable adapter-side last-result state and no second count query.

**Ordering:** select the latest version per logical `doc_id` using the repository's canonical version ordering (highest authoritative version sequence; do not compare opaque version hashes lexically), then order the resulting documents by `doc_id ASC`. If the current schema does not expose a monotonic version sequence, use the canonical current-version pointer already represented by the durable document record; do not invent a timestamp/hash ordering. The listing is tenant-scoped; doc-service still performs a fresh per-principal `can_access` check for every returned candidate. The `truncated` bit has an explicit **candidate-enumeration** meaning: it is true iff more tenant-scoped candidate documents exist beyond the returned candidate page. It does not assert that another ACL-accessible document exists. Preserve this conservative meaning in `AccessibleSourcesResponse.truncated`; do not relabel it as an exact count or as proof of another accessible result. This avoids false negatives without bypassing the required per-principal ACL checks. The response contains only candidates that pass fresh ACL checks.

**Acceptance:** update the shared port, PostgreSQL adapter, callers, and tests atomically within I1-owned paths; cover 0, limit-1, limit, limit+1 candidates, deterministic ordering, multiple versions, tenant isolation and concurrent calls. Update the downstream `AccessibleSourcesResponse.truncated` mapping without returning 501 rows. Preserve no-migration/no-database-operation constraints. Tests/build/lint/type-check/PostgreSQL/runtime remain NOT RUN / DEFERRED.

**Handoff:** I1 owns this signature and all repository/service call-site updates. I2 remains paused; this decision does not release the MCP adapter. SA will review exact changed paths and final SHA after I1's implementation.