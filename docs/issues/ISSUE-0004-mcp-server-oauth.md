# ISSUE-0004 — MCP server and OAuth integration incomplete

- **Status:** Open
- **Severity:** High
- **Updated:** 2026-12-22
- **Affected tasks:** 1.3, 7.1, 7.2, 7.3
- **Affected area:** F7 MCP server and OAuth 2.1

## Verified progress

- Added an OAuth protected-resource metadata route at `/.well-known/oauth-protected-resource`.
- Added bearer-token middleware that uses the shared RS256/JWKS verifier, validates the required scope, returns RFC 9728 `resource_metadata` challenges for missing/invalid bearer tokens, and attaches the verified `TenantContext` to ASGI request state.
- Added an app factory that mounts an ASGI application supplied by the official MCP SDK.
- Added unit tests for metadata, missing/invalid token, JWKS outage, scope rejection and tenant-context propagation. Tests are authored but **NOT RUN / DEFERRED**.

## Remaining work

1. **Task 1.3 — Client Credentials:** task 0.3's authorization-server decision and RFC 8707 `resource` compatibility remain unresolved. No server-owned client credentials flow or downstream token provider exists yet.
2. **Task 7.1 — Runtime wiring:** completed in code: configured `FastMCP.streamable_http_app()` entrypoint, host-owned `session_manager.run()` lifespan, protected mount and public RFC 9728 metadata route. Unit tests are authored but NOT RUN / DEFERRED.
3. **Task 7.2:** implement the four approved tools, three resources and two prompts from the architecture document.
4. **Task 7.3:** call query-api/doc-service using server-owned credentials and never forward the end-user bearer token.
5. **Task 7.2 / 7.3:** implement the approved tools/resources/prompts and downstream server-credential clients; add protocol, auth, scope, tenant-isolation and contract tests. Execute tests only in the later validation phase.

## Impact

The MCP service is not yet runnable end-to-end. The metadata/auth ASGI adapter is a code slice, not a completed MCP server. The missing authorization-server decision prevents a correct, configured Client Credentials implementation.

## Next action

Resolve task 0.3's authorization-server and Resource Indicators compatibility decision, then implement the generic/configured Client Credentials token provider and concrete MCP entrypoint. Continue independent tool/resource implementation without provisioning production credentials or touching production/cloud resources.

## Guardrails

- Use local test keys and stub issuer fixtures.
- Do not provision production OAuth clients or secrets.
- Do not forward user bearer tokens to downstream services.
- Unit-test execution remains **NOT RUN / DEFERRED**.


## Update — 2026-12-22

Task 7.1 runtime wiring was added on `feat/rag-pdf-parser-implementer-1`:
- `services/mcp-server/rag_mcp_server/main.py` creates the configured FastMCP Streamable HTTP app and shared JWT verifier.
- The FastAPI host now enters the MCP SDK session manager for the host lifespan; mounting the child ASGI app alone would not start it.
- The SDK's existing `/mcp` route is mounted behind bearer auth while the RFC 9728 metadata route stays public.
- Auth/lifespan unit tests were updated and authored; execution remains **NOT RUN / DEFERRED**.

Task 1.3 remains unresolved because the task 0.3 authorization-server and RFC 8707 compatibility decision is not present in the approved repository materials. This issue remains open for 1.3, 7.2 and 7.3.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §5.

- F7.1 runtime and F7.2 capability registration are already present on master; F7.2 remains intentionally fail-closed while downstream credentials are unavailable.
- **Implementer 1 owns F1.3/F7.3.** Implement the provider-neutral ClientCredentialsTokenProvider port, token endpoint client, expiry-aware cache and downstream adapter using a fake issuer for tests. Do not wait for the Cognito spike to implement this generic seam.
- Split the audiences: MCP_RESOURCE_URL validates user tokens arriving from the MCP host; QUERY_API_RESOURCE_URL validates the server-owned token arriving at query-api. They must not share one audience setting.
- The outbound token request must use RFC 8707 resource=QUERY_API_RESOURCE_URL and minimum internal scopes. Never forward the user's MCP bearer token.
- Task 0.3 remains a true external dependency: operator must verify Cognito resource-indicator/audience behavior; if unsupported, use the documented Keycloak option. Do not silently drop resource.
- F7.3 is implementation-incomplete; tests remain NOT RUN / DEFERRED. No production OAuth client or secret was provisioned.


## Solution Architect review — 2026-12-22 / Review của Solution Architect — 2026-12-22

**F1.3 partial implementation / F1.3 đã có implementation một phần:** Draft PR #22 adds a provider-neutral `ClientCredentialsTokenProvider`, HTTPX token endpoint adapter, RFC 8707 `resource` parameter, normalized scopes, configurable `client_secret_basic`/`client_secret_post`, and expiry-aware cache keyed by resource + scopes. It keeps `QUERY_API_RESOURCE_URL` distinct from inbound `MCP_RESOURCE_URL`. No production issuer/client/secret is provisioned. Unit coverage is authored but NOT RUN / DEFERRED.

PR #22 bổ sung contract `ClientCredentialsTokenProvider`, HTTPX adapter, tham số RFC 8707 `resource`, chuẩn hóa scope, cấu hình hai phương thức client auth và cache theo resource + scope có xét expiry. `QUERY_API_RESOURCE_URL` được tách khỏi `MCP_RESOURCE_URL`. Chưa provision issuer/client/secret production. Test đã viết nhưng NOT RUN / DEFERRED.

**Remaining blockers / Blocker còn lại:**
1. F7.3 downstream wiring is still absent: query-api and doc-service internal calls must acquire server-owned tokens from this provider and validate the downstream resource audience. Never forward the end-user MCP bearer token.
2. Task 0.3 remains an operator dependency: verify the selected Cognito authorization server accepts RFC 8707 resource indicators and produces the expected resource/audience. If it does not, follow the documented Keycloak fallback; never silently omit `resource`.
3. PR #22 is draft, one commit behind master, and currently reports mergeable=false. Refresh the branch from current master and request review after conflict status is understood. Do not merge based solely on authored tests.

**Handoff / Bàn giao:** Implementer 1 owns F7.3 and should continue adapter wiring against the provider-neutral port using fake issuer fixtures. Keep issuer provisioning/configuration separate until task 0.3 is answered. Implementer 2 must consume the same token-provider contract if MCP capability wiring requires downstream auth; do not implement another credential cache.

Validation: NOT RUN / DEFERRED; no CI or workflows were run.


## PR #22 branch freshness — 2026-12-22 / Độ mới branch PR #22 — 2026-12-22

PR #22 remains draft/open for the provider-neutral Client Credentials token provider. The latest compare against master `ba677eaa214cdb18c63461208fbcf4849fa8b975` reports 16 commits ahead / 31 behind (diverged). Its generic token-provider work is still separable from the external operator decision at task 0.3. Implementer 1 must refresh only F1.3-owned files onto current master, preserving the latest task ledger and all even-task changes. Do not select/provision a production issuer or credentials from assumption.

PR #22 vẫn draft/open cho Client Credentials token provider trung lập provider. So sánh mới nhất với master `ba677eaa214cdb18c63461208fbcf4849fa8b975`: 16 ahead / 31 behind, branch diverged. Phần token provider có thể tiếp tục độc lập với quyết định operator task 0.3. Implementer 1 chỉ refresh file F1.3 sở hữu lên master mới nhất, không ghi đè task ledger hoặc thay đổi của Implementer 2. Không tự chọn/provision issuer hoặc credential production.


## SA decision and F7.3 handoff — 2026-12-22 / Quyết định SA và bàn giao F7.3

The identity gap escalated on PR #34 is resolved by QA-0012 and ADR-0001 §15. Use server-owned Client Credentials bearer plus separate RS256 short-lived identity assertion. Query-api requires both, validates assertion trust/time/actor and one-time jti with Redis SET-NX; replay-store outage fails closed. No incoming user bearer passthrough or unsigned identity headers. I1 owns signer/verifier/config/outbound wiring and tests. I2 owns no auth delegation paths.

Khoảng trống identity nêu trên PR #34 đã được giải quyết tại QA-0012 và ADR-0001 §15. Dùng Client Credentials bearer do server sở hữu cộng assertion RS256 ngắn hạn riêng. Query-api bắt buộc cả hai, xác thực trust/time/actor và jti một lần qua Redis SET-NX; replay-store outage fail-closed. Không forward bearer user và không dùng identity header không chữ ký. I1 sở hữu signer/verifier/config/outbound wiring và tests. I2 không sở hữu auth delegation.

Task 0.3 remains only an issuer-specific operator decision for Cognito RFC 8707/resource support; it does not block provider-neutral F1.3 or this F7.3 contract. Do not invent production issuer or secrets.

Task 0.3 chỉ còn là quyết định operator theo issuer cụ thể về Cognito RFC 8707/resource; không chặn F1.3 provider-neutral hoặc contract F7.3 này. Không tự tạo issuer hay secret production.


## Live review — PR #35 and F7.2/F7.3 split — 2026-12-22 / Rà soát trực tiếp — PR #35 và phân tách F7.2/F7.3

PR [#35](https://github.com/phanthienquoc/chat-template/pull/35) is the current I1 F1.3/F7.3-auth candidate, 29 commits ahead / 0 behind master `321ed2ce2c9e52003948bf43db064cdcb6d62ec7`. It adds the provider-neutral Client Credentials provider, RS256 identity assertion signer/verifier, outbound dual-auth headers and query-api dual-auth validation with authored tests. All validation remains NOT RUN / DEFERRED.

PR #35 hiện là candidate F1.3/F7.3-auth của I1, 29 commit ahead / 0 behind master `321ed2ce2c9e52003948bf43db064cdcb6d62ec7`. PR bổ sung Client Credentials provider trung lập, signer/verifier assertion RS256, outbound dual-auth headers và query-api dual-auth validation cùng test source. Mọi validation vẫn NOT RUN / DEFERRED.

**Remaining F7.3 gap / Khoảng trống F7.3 còn lại:** PR description says MCP capability registry still uses `UnavailableMcpBackend`. The current query-api contract identified by the PR is `POST /v1/query`; exact downstream routes/DTOs for the approved PDF/CSV tools and resources are not established in this PR. Do not mark F7.3 complete.

**Decision / Quyết định:** I1 keeps PR #35 limited to F1.3/F7.3 authentication. I2 owns the even F7.2 capability/backend slice after mapping the approved four tools, three resources and two prompts to existing documented downstream contracts. Do not invent routes, DTOs or resource URI templates. Query calls may use the existing `POST /v1/query` contract only. Until PDF/CSV endpoint specs are found in approved docs, I2 may implement typed registry interfaces and fail-closed capability metadata but must not implement guessed HTTP operations. See [QA-0013](../qas/QA-0013-f7-3-mcp-backend-source-boundary.md).

**Handoff / Bàn giao:** I1 resolves PR #35 review findings on auth-owned paths only. I2 continues F5.4 as primary even task, then F7.2 registry/backend source on its own paths; do not edit I1 signer/verifier/token-provider files or F2.1 repository paths. SA must confirm the approved PDF/CSV downstream interface before concrete adapters are written.



## Verified MCP backend contract gap — QA-0013 / Khoảng trống backend MCP đã xác minh — QA-0013

The master MCP capability registry already defines four tools (`search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`), three resource templates (document metadata, document page, CSV schema) and two prompts. It also defines a typed `McpBackend` port with seven methods. However PR #35 still injects `UnavailableMcpBackend`; the newly created `McpDownstreamAuth` is attached to app state but is not yet consumed by a concrete backend.

Registry MCP trên master đã định nghĩa bốn tools (`search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`), ba resource templates (document metadata, document page, CSV schema) và hai prompts. Registry cũng có typed `McpBackend` port gồm bảy methods. Tuy nhiên PR #35 vẫn inject `UnavailableMcpBackend`; `McpDownstreamAuth` mới được gắn vào app state nhưng chưa được backend cụ thể sử dụng.

Current doc-service routes do not cover source listing, document metadata/page or CSV schema. Query-api `POST /v1/query` returns SSE and is not a direct typed replacement for the `McpSearchOutput` methods. I2/F7.2 must add typed downstream DTOs/routes or locate an already approved interface; do not invent route paths or accept tenant IDs from tool input. The downstream adapter must propagate the service bearer plus signed identity assertion from QA-0012, and doc-service must enforce tenant/document ACL independently.

Doc-service routes hiện chưa cover list source, document metadata/page hoặc CSV schema. Query-api `POST /v1/query` trả SSE và không phải typed replacement trực tiếp cho các method `McpSearchOutput`. I2/F7.2 phải bổ sung typed downstream DTO/routes hoặc tìm interface đã duyệt; không tự tạo route path và không nhận tenant ID từ tool input. Downstream adapter phải truyền service bearer cộng signed identity assertion theo QA-0012; doc-service phải tự enforce tenant/document ACL.

See [QA-0013](../qas/QA-0013-f7-3-mcp-backend-source-boundary.md). F7.3 remains incomplete until the concrete backend consumes the auth adapter and all approved capabilities have working, typed downstream mappings.


## F7.3/F11.1 same-file integration handoff — PR #35 and #40 / Bàn giao tích hợp cùng file

PR #35 remains the I1 F1.3/F7.3 authentication candidate. PR #40 adds I1 F11.1 audit integration and both change services/mcp-server/rag_mcp_server/main.py. When integrating, preserve the signed identity assertion/downstream auth wiring from #35 and audit wrapper from #40. Compare both against current master; do not take either branch's full file as an overwrite. F7.3 remains IN PROGRESS while the concrete backend consumes the downstream auth client; F7.2 capability/backend ownership remains with I2 and must not duplicate token provider or auth files.

PR #35 vẫn là candidate auth F1.3/F7.3 của I1. PR #40 bổ sung audit F11.1 và cả hai cùng sửa main.py MCP. Khi tích hợp phải giữ signed identity assertion/downstream auth từ #35 và audit wrapper từ #40. So sánh cả hai với master; không lấy nguyên file từ một branch. F7.3 vẫn IN PROGRESS cho tới khi concrete backend dùng downstream auth client; F7.2 thuộc I2 và không được tạo token provider/auth files thứ hai.


## Fresh-master auth/audit integration — PR #44 (2026-12-22) / Tích hợp auth/audit fresh-master — PR #44 (2026-12-22)

PR #44 combines the reviewed auth/identity source from PR #35 with the OTel/audit source from PR #43. It is 57 ahead / 7 behind master and contains stale documentation snapshots; do not merge as-is. I1 owns a fresh-master reapplication of auth and observability source paths, preserving both the RS256 identity assertion + server-owned Client Credentials flow and the AuditedMcpBackend/OTel wiring. Do not overwrite MCP main.py wholesale.

The MCP entrypoint still registers UnavailableMcpBackend in the current PR #35 description. F7.3 therefore remains end-to-end incomplete until I2's concrete F7.2 backend consumes I1's downstream auth port. I2 must not create another token provider. Task 0.3 remains issuer-specific operator verification; it does not block provider-neutral code. See QA-0017.

PR #44 gộp auth và observability nhưng branch diverged và chứa tài liệu cũ; không merge nguyên trạng. I1 phải reapply source auth/audit trên master mới nhất, giữ cả identity assertion và audit wrapper. MCP vẫn dùng UnavailableMcpBackend, nên F7.3 chưa end-to-end cho tới khi I2 nối backend F7.2 qua auth port hiện có.



## QA-0018 decision — Cognito scope wire normalization / Quyết định QA-0018 — Chuẩn hóa scope wire Cognito

The PR #44 scope question is resolved at source-contract level. Keep canonical colon-delimited internal scopes and signed assertion scopes. Add a finite Cognito-only mapper at the token-provider/verifier boundary; for configured resource-server identifier `rag`, map canonical `rag:query` to wire `rag/query` and map back only on exact configured match. Unknown mappings fail closed; no generic delimiter substitution and no silent scope dropping. I1 owns implementation/tests; I2 consumes canonical verified scopes and must not add Cognito parsing or another token provider. Task 0.3 remains open for operator verification of RFC 8707 resource handling and actual issuer audience/scope behavior. See [QA-0018](../qas/QA-0018-cognito-scope-wire-normalization.md) and ADR-0001 §16.

Câu hỏi scope nêu trong PR #44 đã được giải quyết ở cấp source contract. Giữ scope nội bộ và scope assertion đã ký dạng canonical dấu hai chấm. Thêm mapper riêng cho Cognito tại ranh giới token-provider/verifier; với resource-server identifier cấu hình là `rag`, map `rag:query` sang wire `rag/query`, và chỉ map ngược khi khớp chính xác cấu hình. Mapping lạ fail-closed; không thay delimiter tổng quát và không âm thầm bỏ scope. I1 sở hữu implementation/tests; I2 dùng canonical scope đã xác thực, không parse Cognito và không tạo token provider thứ hai. Task 0.3 vẫn mở để operator xác minh RFC 8707 resource và audience/scope thực tế của issuer. Xem [QA-0018](../qas/QA-0018-cognito-scope-wire-normalization.md) và ADR-0001 §16.


## Cognito M2M audience decision — QA-0021 / Quyết định audience Cognito M2M — QA-0021

Current AWS documentation says Cognito RFC 8707 resource binding cannot be requested for client-credentials M2M. Cognito remains an inbound user issuer candidate only. Downstream MCP→query-api service bearer must use a separate resource-capable generic OIDC/Keycloak-compatible issuer with exact query-api audience, allowed client actor and canonical `rag:query`. Keep the separate RS256 delegated user assertion. QA-0018 Cognito scope mapping applies only to inbound user tokens. See [QA-0021](../qas/QA-0021-cognito-m2m-service-audience.md) and [ISSUE-0013](ISSUE-0013-cognito-m2m-resource-audience.md).

Tài liệu AWS hiện tại cho biết Cognito không hỗ trợ RFC 8707 resource binding với client-credentials M2M. Cognito chỉ còn là ứng viên issuer inbound user. Service bearer MCP→query-api phải dùng generic OIDC/Keycloak-compatible issuer riêng có exact query-api audience, client actor được phép và canonical `rag:query`. Giữ RS256 delegated user assertion riêng. Mapper Cognito QA-0018 chỉ áp dụng inbound user token. Xem [QA-0021](../qas/QA-0021-cognito-m2m-service-audience.md) và [ISSUE-0013](ISSUE-0013-cognito-m2m-resource-audience.md).

 
## SA scheduled run 10 — F7.2 boundary decision / Quyết định ranh giới F7.2

Decision recorded in QA-0013 and GitHub handoff comment #7984784860. The existing typed capability registry/port and fail-closed UnavailableMcpBackend are accepted as the current source-only scaffold. F7.2 remains BLOCKED / NOT COMPLETE: no concrete downstream backend may be implemented until versioned typed DTOs and route ownership are approved for PDF search, CSV semantic, CSV SQL, source listing, document metadata/page and CSV schema. The existing POST /v1/query SSE contract is not a typed substitute.

Keep four tools, three resource templates and two prompts as metadata only; do not report successful operations while the backend is unavailable. No guessed routes/DTOs/URI templates/SQL semantics/tenant inputs. Tenant derives only from verified assertion context. The missing contract must define scopes, ACL enforcement, bounds, typed errors, and service-bearer + RS256 assertion propagation. Shared DTOs: rag-contracts; route implementations: doc-service/query-api; MCP adapter: I2 only after exact signatures are approved.

I2 is released from repeated F7.2 retries and assigned SA second-pass source review #84 → #79 → #80, each in its existing owned paths only. I1 retains P0 fresh-master reapplication of the 21 I1-owned paths from PR #85 head f228a60a21bdbfba67301b23f3800e86d4447708 onto master ed28799c3cd4ec1234269f171afffe8efcc5d693, excluding stale docs/ledger/issue/history. No PR merge or force-push.

Quyết định: QA-0013 chấp nhận registry/typed port và UnavailableMcpBackend fail-closed làm scaffold source-only. F7.2 vẫn BLOCKED / CHƯA HOÀN TẤT cho tới khi có DTO typed có version và phân công route cho đủ PDF search, CSV semantic/SQL, source listing, document metadata/page, CSV schema. POST /v1/query trả SSE không thay thế typed contract. Giữ 4 tools/3 resources/2 prompts ở dạng metadata, không báo thành công giả. Không tự đoán route/DTO/URI/SQL/tenant. I2 chuyển sang review độc lập #84 → #79 → #80; I1 tiếp tục fresh-master reapplication #85. Validation NOT RUN / DEFERRED.


## SA scheduled run 32 — source review and next handoff / Rà soát source và bàn giao tiếp — 2026-12-24

I1's latest PR #104 head is `59951f7b8169b18765c5dd4e939bed434f4753b0`, based on exact shared-storage PR #94 head `e680ce92ceebed496cd99e9bb4cb048459805001`. The latest I1 handoff is comment #8022554291. QA-0034 migration #006, immutable DocumentListing and pointer-based get/list reads are now present on the branch.

SA found one remaining QA-0034 violation in `PostgresDocumentRepository.load_deletion_context()`: it still selects a version using `ORDER BY created_at DESC`. Finding #8022986535 on PR #104 requires a tenant/document-scoped join through `documents.current_version_hash`, fail-closed handling for NULL/unresolved pointer, and regression-test source for timestamp-vs-current-pointer and unresolved-pointer cases. I1 must also confirm all version-write paths across repository/service source; the reviewed adapter currently shows the initial create path as its only version INSERT, with version and pointer update in one transaction.

I1 remains P0 on the existing branch. After the narrow correction, continue durable DocumentService wiring and sanitized 503 mapping for `DocumentVersionUnavailable`, repository-backed metadata/source/CSV-schema operations, remaining available QA-0031 query-api/doc-service routes, dual-auth/ACL/error/endpoint tests, and final exact SHA/path/seven-signature inventory. Page remains sanitized 503 under QA-0032. Keep PR #104 Draft/unmerged and preserve exact #94 dependency ancestry.

I2 remains paused until SA accepts I1's complete dependency handoff. All tests, lint, type-check, build, CI, PostgreSQL integration, migration execution and runtime remain NOT RUN / DEFERRED. No merge, force-push, workflow, migration/database execution, deployment or cloud operation.

---

## Tiếng Việt

Head PR #104 mới nhất của I1 là `59951f7b8169b18765c5dd4e939bed434f4753b0`, dựa trên dependency storage #94 head chính xác `e680ce92ceebed496cd99e9bb4cb048459805001`. Handoff mới nhất của I1 là comment #8022554291. Migration #006 theo QA-0034, DocumentListing immutable và get/list đọc qua pointer đã có trên branch.

SA phát hiện một vi phạm QA-0034 còn lại trong `PostgresDocumentRepository.load_deletion_context()`: query vẫn chọn version bằng `ORDER BY created_at DESC`. Finding #8022986535 trên PR #104 yêu cầu join tenant/document qua `documents.current_version_hash`, fail-closed khi pointer NULL/unresolved, và regression-test source cho trường hợp timestamp khác current pointer và pointer chưa resolve. I1 cũng phải xác nhận toàn bộ version-write paths trong repository/service source; adapter đã review hiện chỉ thấy initial create INSERT version, update pointer trong cùng transaction.

I1 tiếp tục P0 trên branch hiện tại. Sau fix hẹp, hoàn thiện durable DocumentService wiring và sanitized 503 cho `DocumentVersionUnavailable`, các operation metadata/source/CSV-schema dựa trên repository, query-api/doc-service routes QA-0031 còn khả dụng, dual-auth/ACL/error/endpoint tests, rồi bàn giao final SHA/path/inventory đủ bảy signatures. Page tiếp tục sanitized 503 theo QA-0032. PR #104 giữ Draft/unmerged và bảo toàn dependency ancestry #94.

I2 tiếp tục paused cho đến khi SA chấp nhận dependency I1 hoàn chỉnh. Tests, lint, type-check, build, CI, PostgreSQL integration, migration execution và runtime đều NOT RUN / DEFERRED. Không merge, force-push, workflow, migration/database execution, deployment hoặc cloud operation.
