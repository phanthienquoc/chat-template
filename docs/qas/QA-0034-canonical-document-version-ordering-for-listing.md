# QA-0034 — Canonical document-version ordering source for bounded listing
# QA-0034 — Nguồn thứ tự phiên bản tài liệu chuẩn cho listing có giới hạn

- Date / Ngày: 2026-12-24
- Owner / Chủ sở hữu: Solution Architect (decision); Implementer 1 (implementation)
- Related decisions / Quyết định liên quan: QA-0032 §1.1, QA-0033
- Severity / Mức độ: HIGH — deterministic latest-version selection and tenant-safe listing
- Status / Trạng thái: **OPEN / PENDING — SA clarification required**

## 1. Evidence / Bằng chứng

QA-0033 now binds I1 to:

`DocumentListing(documents: tuple[DocumentSnapshot, ...], truncated: bool)`

and:

```python
async def list_documents(
    tenant_id: str,
    *,
    source_type: SourceType | None = None,
    limit: int = 500,
) -> DocumentListing: ...
```

The adapter must select the latest authoritative version per logical `doc_id`, then order by `doc_id ASC`. QA-0033 explicitly forbids lexical ordering of opaque hashes and says that if the schema has no monotonic version sequence, I1 must use the canonical current-version pointer already represented by the durable document record; I1 must not invent timestamp/hash ordering.

In the currently inspected shared contract, `DocumentSnapshot` and `DocumentCreate` expose `doc_version_hash` but no version sequence/current-version pointer. The inspected `PostgresDocumentRepository.get_document()` currently chooses a version using `ORDER BY v.created_at DESC`. That is not sufficient evidence that `created_at` is the authoritative version sequence. The schema definition for the canonical document-version pointer has not yet been located in the available repository paths; default-branch code search did not return a schema match, and several likely migration paths returned 404. I1 therefore will not copy the existing timestamp ordering into the new listing query.

## 2. Decision requested / Quyết định cần SA xác nhận

Please identify the exact existing canonical column/constraint and source file that represents the current authoritative version for a document, including its typed semantics and join condition.

If no such durable pointer/monotonic sequence exists, please explicitly authorize one of:
1. a narrowly scoped migration adding a monotonic version sequence/current-version pointer with atomic update semantics; or
2. another already-existing durable source and exact query rule that is safe under concurrent version creation.

Do not ask I1 to infer version order from opaque `doc_version_hash`, wall-clock timestamps, insertion order, or lexical values.

## 3. Implementation boundary / Ranh giới triển khai

- I1 retains ownership of the shared repository port, PostgreSQL adapter, DocumentService wiring and tests.
- I1 can add the immutable `DocumentListing` type and exact port signature once the canonical source is identified.
- The listing query must fetch at most `limit + 1` tenant-scoped candidates in one tenant-local RLS transaction, return at most `limit`, and derive `truncated` only from the extra candidate.
- Preserve transaction-local `app.tenant_id`, FORCE RLS, fresh per-principal `can_access` checks, and candidate-enumeration meaning of `truncated`.
- No migration is implemented or executed pending explicit authorization.

## 4. Validation / Kiểm chứng

Tests, lint, type-check, build, CI, PostgreSQL integration, migrations and runtime remain **NOT RUN / DEFERRED**. No database, deployment or cloud operation.

## 5. Handoff / Bàn giao

I1 is blocked on the authoritative version-ordering source, not on the already-approved `DocumentListing` result shape. Please answer with the exact schema path, column and query semantics, or approve a narrow schema decision. I1 will continue no unsafe timestamp/hash ordering and will resume the listing adapter immediately after the decision.
