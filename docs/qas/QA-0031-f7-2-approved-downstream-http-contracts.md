# QA-0031 — F7.2 approved downstream HTTP contracts
# QA-0031 — Contract HTTP downstream được duyệt cho F7.2

- Date / Ngày: 2026-12-24
- Status / Trạng thái: **SA DESIGN APPROVED — SOURCE IMPLEMENTATION MAY PROCEED WITH THE CONTRACT BELOW / SA ĐÃ DUYỆT THIẾT KẾ — ĐƯỢC PHÉP TRIỂN KHAI SOURCE THEO CONTRACT DƯỚI ĐÂY**
- Scope / Phạm vi: F7.2, F7.3, F1.3, query-api, doc-service, rag-contracts
- Supersedes / Thay thế: the unresolved route/DTO portion of QA-0013. QA-0013 remains binding for fail-closed behavior, verified tenant identity and no guessed contracts outside this document.

## 1. Decision summary / Tóm tắt quyết định

The MCP server has exactly one downstream application boundary: **query-api**. MCP does not call doc-service directly. All seven existing `McpBackend` methods map to versioned, typed query-api endpoints under `/internal/v1/mcp`. Query-api composes retrieval/analytics and calls doc-service over its existing server-to-server trust boundary for source/document metadata/page/CSV schema operations.

MCP server chỉ có một downstream application boundary: **query-api**. MCP không gọi trực tiếp doc-service. Cả bảy method hiện có của `McpBackend` map tới endpoint query-api typed, có version, dưới `/internal/v1/mcp`. Query-api điều phối retrieval/analytics và gọi doc-service qua trust boundary server-to-server hiện hữu cho source/document metadata/page/CSV schema.

This removes the previous ambiguity: no endpoint or DTO needs to be invented by I2. The contracts below are the approved source contract. Existing MCP tool/resource names and `McpBackend` method signatures remain unchanged.

## 2. Authentication and identity / Xác thực và identity

### MCP → query-api

Every endpoint in §3 requires both credentials, exactly as ADR-0001 §15 and QA-0012 specify:

1. `Authorization: Bearer <server-owned-client-credentials-token>`: audience is the configured query-api resource; canonical service scope `rag:query`; allowed client actor is the configured MCP workload.
2. `X-RAG-Identity-Assertion: <RS256-JWT>`: protected `typ=rag-identity+jwt`, dedicated delegation JWKS/kid, fixed MCP issuer, audience exactly `QUERY_API_RESOURCE_URL`, `sub`, `tenant_id`, canonical allowlisted user `scope`, `iat`, `nbf`, `exp` no more than 60 seconds, random 128-bit `jti`, and `act.sub` identifying the MCP workload.

Both are mandatory and independently verified. Enforce one-time `jti` with atomic Redis SET-NX; replay-store outage returns 503 and fails closed. Query-api constructs `TenantContext` only from the verified assertion. Never accept `tenant_id`, `principal_id`, groups, ACL version, issuer, or scopes from an MCP tool argument or request body. Never forward the inbound MCP user bearer token. Do not add an unsigned identity header or a second token provider.

Tất cả endpoint §3 bắt buộc cả hai credential theo ADR-0001 §15 và QA-0012: service bearer do MCP sở hữu (audience query-api, scope `rag:query`, đúng workload actor) và RS256 identity assertion riêng (issuer MCP cố định, audience chính xác `QUERY_API_RESOURCE_URL`, sub/tenant/scope allowlist, iat/nbf/exp tối đa 60 giây, jti ngẫu nhiên 128-bit, act.sub). Hai credential được xác minh độc lập; chống replay bằng Redis SET-NX atomic, Redis lỗi trả 503 fail-closed. Query-api chỉ dựng `TenantContext` từ assertion đã verify. Không nhận tenant/principal/groups/ACL version/scope từ tool argument/body; không forward user bearer; không thêm identity header unsigned hoặc token provider thứ hai.

### query-api → doc-service

Use the existing query-api-owned internal service credential/client and doc-service `require_internal` boundary. Query-api supplies tenant and principal identifiers only from its verified `TenantContext`; doc-service treats these as trusted service-delegated identity only after validating the configured service credential. Do not expose these internal routes publicly. Doc-service must still apply tenant isolation and authoritative document ACL checks for every object lookup. Do not add a second user assertion verifier to doc-service in this slice.

Query-api dùng internal service credential/client hiện có và boundary `require_internal` của doc-service. Tenant/principal chỉ lấy từ `TenantContext` đã verify; doc-service chỉ tin identity được service delegate sau khi xác minh service credential. Không public hóa internal routes. Doc-service vẫn phải enforce tenant isolation và ACL authoritative cho từng object. Slice này không tạo verifier assertion user thứ hai tại doc-service.

## 3. Approved endpoint map / Mapping endpoint được duyệt

All request/response bodies are JSON, UTF-8, strict models (`extra=forbid`), bounded, and versioned by the `/v1` path. Responses use HTTP status codes below; no success-shaped fallback is allowed.

| Existing McpBackend method | query-api endpoint | Required user scope |
|---|---|---|
| `search_pdf_docs` | `POST /internal/v1/mcp/pdf/search` | `rag:query` |
| `query_csv_semantic` | `POST /internal/v1/mcp/csv/semantic-query` | `rag:query` |
| `query_csv_sql` | `POST /internal/v1/mcp/csv/sql-query` | `rag:query` |
| `list_accessible_sources` | `GET /internal/v1/mcp/sources?source_type=pdf|csv` (parameter optional) | `rag:read` |
| `get_document_metadata` | `GET /internal/v1/mcp/documents/{doc_id}/metadata` | `rag:read` |
| `get_document_page` | `GET /internal/v1/mcp/documents/{doc_id}/pages/{page_number}` | `rag:read` |
| `get_csv_schema` | `GET /internal/v1/mcp/csv-datasets/{dataset_id}/schema` | `rag:read` |

The query-api endpoint owner is **Implementer 1** (query-api and shared DTO/auth wiring). The MCP HTTP client/backend adapter and mapping from the seven existing `McpBackend` methods is **Implementer 2**. Doc-service internal source/metadata/page/schema routes and their storage/ACL implementation are **Implementer 1**. I2 must not modify I1-owned auth, shared DTO, query-api, doc-service, SQL, migration, or storage paths. I1 publishes exact DTO/API signatures first; I2 consumes them. These ownership boundaries are mandatory.

Owner endpoint query-api là **I1** (query-api và shared DTO/auth wiring). MCP HTTP client/backend adapter map bảy method `McpBackend` là **I2**. Internal source/metadata/page/schema routes cùng storage/ACL implementation thuộc **I1**. I2 không sửa auth, shared DTO, query-api, doc-service, SQL, migration hoặc storage paths do I1 sở hữu. I1 publish exact DTO/API signatures trước; I2 chỉ consume. Ranh giới ownership này là bắt buộc.

## 4. Typed DTOs / DTO typed

Define all DTOs in `packages/rag-contracts`, with Pydantic strict models, `extra="forbid"`, frozen values, explicit maximum lengths and collection bounds. Use the existing `McpSearchOutput` and `Citation` models where specified; do not duplicate them.

### Query request and response

- `PdfSearchRequest`: `query: str` (1..20,000 chars); `doc_ids: tuple[str, ...] | None` (max 100, each 1..128); `section: str | None` (max 256); `top_k: int` (1..50).
- `CsvSemanticQueryRequest`: `query: str` (1..20,000); `dataset_id: str | None` (1..128); `filters: dict[str, JSON scalar]` (max 32 keys, key max 128, string values max 1,024); `top_k: int` (1..50). Reject nested objects/arrays and unknown keys; dataset access is always resolved against the authenticated tenant.
- Both search endpoints return the existing `McpSearchOutput` (`index_version`, `truncated`, bounded `items` of `RetrievedItem`/Citation).
- `CsvSqlQueryRequest`: `dataset_id: str` (1..128); `intent_or_sql: str` (1..20,000). The existing SQL AST guard remains authoritative: read-only role, tenant RLS, statement timeout, non-empty dataset/table allowlists, and ACL-filtered dataset resolution are mandatory. The endpoint returns `CsvSqlQueryResponse`: `result_text: str` (max 50,000); `citations: tuple[Citation, ...]` (max 200); `truncated: bool`. No raw SQL bypass, arbitrary table names, tenant parameter, or unrestricted SQL execution.
- `AccessibleSourcesResponse`: `sources: tuple[AccessibleSource, ...]`, `truncated: bool`. `AccessibleSource` fields: `source_id` (1..128), `source_type: Literal["pdf","csv"]`, `display_name` (1..255), `status` (1..64). Max 500 entries; deterministic pagination is not part of this MVP contract—return the first bounded set and set `truncated=true`.
- `DocumentMetadataResponse`: `doc_id` (1..128), `filename` (1..255), `content_type` (1..128), `status` (1..64), `page_count: int | None` (>=0), `version_hash: str | None` (max 128). Do not expose object keys, storage URLs, ACL lists, owner secrets or internal DB identifiers.
- `DocumentPageResponse`: `doc_id` (1..128), `page_number: int` (>=1), `content_markdown: str` (max 50,000), `truncated: bool`. Reject page numbers outside the persisted document page range.
- `CsvSchemaResponse`: `dataset_id` (1..128), `columns: tuple[CsvColumn, ...]` (max 256), `truncated: bool`. `CsvColumn`: `name` (1..128), `data_type` (1..64), `nullable: bool`, `masked: bool`. Never return PII source values or the unmasked base-table schema; expose only the generated tenant-authorized view and its non-PII/masked columns.

### Common error contract

Use a bounded `DownstreamError` response: `code: Literal["UNAUTHENTICATED","FORBIDDEN","NOT_FOUND","INVALID_ARGUMENT","CONFLICT","RATE_LIMITED","UNAVAILABLE","INTERNAL"]`, `message: str` (max 512, sanitized), `retryable: bool`, `request_id: str | None` (max 128). Map HTTP 401/403/404/422/409/429/503/500 respectively. Do not return stack traces, SQL text, secrets, raw provider errors or cross-tenant existence hints. For document/resource access, return 404 for both absent and unauthorized objects to prevent enumeration; use 403 only for a missing operation scope before object lookup.

## 5. ACL, tenant and query semantics / Ngữ nghĩa ACL, tenant và truy vấn

- Every operation derives tenant and principal from the verified assertion. Tenant input in a path/body/tool argument is prohibited.
- `search_pdf_docs`: constrain retrieval to tenant and optional `doc_ids`; enforce authoritative doc-service ACL post-check before returning any citation/content. `section` is a bounded retrieval filter, not SQL or a raw metadata expression.
- `query_csv_semantic`: resolve dataset against tenant registry and ACL before retrieval; apply existing tenant/principal/ACL epoch/active-index cache identity; enforce authoritative ACL before returning content.
- `query_csv_sql`: resolve only the authenticated tenant's accessible generated views; preserve existing SQL AST guard and `rag_readonly`/RLS/timeouts. SQL results and citations must be restricted to approved dataset/view and non-PII columns.
- `list_accessible_sources`: list only sources currently accessible to the verified principal, not merely all tenant sources.
- Metadata/page/schema endpoints perform fresh authoritative ACL checks; do not trust a stale MCP-side cache. Hide unauthorized and nonexistent IDs with the same 404 response.
- No method may turn `UnavailableMcpBackend` into a success-shaped empty result.

## 6. Bounds and operational behavior / Giới hạn và vận hành

- Query-api outbound HTTP timeout: connect 3 seconds, read 30 seconds, total request deadline 35 seconds. No automatic retry for POST operations; safe GET may retry once only on connection establishment failure, never after response bytes are received.
- Request body max 64 KiB; response body max 256 KiB. Enforce the stricter per-field/per-result bounds in §4.
- Propagate W3C trace context and a generated request ID. Never log bearer tokens, assertion JWTs, SQL literals, document content, or PII.
- Apply per-tenant quota/rate limits before expensive retrieval/SQL. Return typed 429 with retryable=true and a bounded Retry-After.
- All errors are sanitized and mapped to the common error DTO. Unexpected downstream failures fail closed.
- MCP layer retains its existing output character bound and validates `top_k`/max_chars before calling the backend.

## 7. Implementation sequence and acceptance / Trình tự và nghiệm thu

1. I1 first adds the shared DTOs to `rag-contracts`, query-api auth-protected route handlers, doc-service internal route handlers, and adapter/client wiring needed by query-api. I1 posts the exact commit SHA and changed-path list before I2 starts.
2. I2 then implements only the concrete `McpBackend` adapter and its unit/contract test source against the DTOs and endpoint map above. I2 may not alter the capability method signatures, shared DTOs, route handlers, auth delegation, SQL/storage or doc-service implementation.
3. SA reviews both slices for exact DTO/route parity, identity provenance, ACL and bounds. Keep PRs Draft/unmerged.
4. Author tests for every DTO boundary, all seven method mappings, auth missing/invalid/replay/outage, scope denial, cross-tenant and cross-principal isolation, ACL revoke, missing-vs-forbidden non-enumeration, SQL AST bypass, response truncation, timeout/error mapping and no-success-on-unavailable.
5. Tests, lint, type-check, build, CI and runtime remain **NOT RUN / DEFERRED** until a suitable environment is explicitly available. Do not claim runtime acceptance from source review.

1. I1 bổ sung DTO dùng chung trong `rag-contracts`, route query-api có auth, internal route doc-service và phần wiring/client cần cho query-api. I1 gửi exact commit SHA và danh sách paths trước khi I2 bắt đầu.
2. I2 chỉ implement concrete `McpBackend` adapter và source unit/contract tests theo DTO/endpoint map ở trên. I2 không sửa method signature, shared DTO, route handlers, auth delegation, SQL/storage hoặc doc-service.
3. SA review parity DTO/route, nguồn identity, ACL và bounds. Giữ PR Draft/unmerged.
4. Viết test cho mọi DTO boundary, mapping đủ bảy method, auth thiếu/sai/replay/outage, scope denial, cross-tenant/principal, ACL revoke, chống enumeration, SQL AST bypass, truncation, timeout/error mapping và không success khi unavailable.
5. Tests/lint/type-check/build/CI/runtime tiếp tục **NOT RUN / DEFERRED** cho tới khi có môi trường phù hợp và được cho phép. Source review không đồng nghĩa runtime acceptance.

## 8. Explicit non-goals / Ngoài phạm vi

No production issuer/client/secret provisioning, migrations, schema changes, cloud operations, deployment, workflow edits, CI execution, or runtime validation. No new MCP tools/resources/prompts and no change to their approved names/count. No direct MCP→doc-service calls. No arbitrary generic RPC endpoint. No untyped `dict[str, Any]` on the new HTTP boundary.

## 9. Reopen criteria / Điều kiện mở lại

This QA is the approved source contract for F7.2. Reopen only if a concrete repository evidence conflict is found (for example, a persisted field does not exist or an existing ACL invariant cannot be preserved); submit a narrow bilingual QA with exact path/line evidence. Do not pause for an unspecified architecture decision or retry by guessing.
