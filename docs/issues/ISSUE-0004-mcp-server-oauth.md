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

## Implementer 1 code-only update — 2026-12-22 / Cập nhật code-only Implementer 1 — 2026-12-22

**F1.3 provider-neutral source refreshed on branch** `feat/rag-mvp-implementer-1-f1-3-f7-3-fresh` from current master:
- Shared `AccessToken` and `ClientCredentialsTokenProvider` contracts.
- HTTPX Client Credentials provider with RFC 8707 `resource`, normalized scopes, Basic/Post client auth, expiry safety skew, and single-flight refresh.
- Token cache key explicitly includes token endpoint/issuer, client ID, resource and normalized scopes.
- Separate `QUERY_API_RESOURCE_URL` from inbound `MCP_RESOURCE_URL`; configuration remains operator-supplied. No production client or secret provisioned.
- Unit test source re-applied and retained; NOT RUN / DEFERRED.

**F7.3 blocker / Blocker F7.3:** ADR-0001 §5 says use server-owned downstream Client Credentials and never forward the inbound MCP user bearer. Query-api currently derives `TenantContext` from the inbound end-user JWT. A service client-credentials token alone does not carry the end-user subject/tenant, and approved docs do not define a trusted delegation/assertion mechanism. Unsigned tenant/principal headers are unsafe. New bilingual [QA-0012](../qas/QA-0012-f7-3-downstream-identity-delegation.md) requests SA to select token exchange, signed short-lived identity assertion, or another explicit trust contract. F7.3 wiring remains blocked pending that decision; no guessed identity propagation was implemented.

**Validation:** tests, lint, type-check, build, CI and runtime remain **NOT RUN / DEFERRED**. No OAuth production credentials or infrastructure were provisioned.
