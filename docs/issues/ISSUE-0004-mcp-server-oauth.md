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


## Implementer 1 update — 2026-12-22 / Cập nhật Implementer 1 — 2026-12-22

- Added the provider-neutral `ClientCredentialsTokenProvider` contract and an HTTPX implementation that sends the RFC 8707 `resource` parameter, supports explicit `client_secret_basic` and `client_secret_post` methods, normalizes scope ordering, and caches tokens by resource + scopes until the configured expiry safety window.
- Added server-owned OAuth client settings and `QUERY_API_RESOURCE_URL` separately from `MCP_RESOURCE_URL`. The end-user MCP bearer token is not used by this provider.
- Added tests for resource/scope request content, both client authentication methods, cache isolation, short token lifetimes, endpoint errors and invalid inputs. Tests are **NOT RUN / DEFERRED**.
- Remaining: wire the provider into the downstream query-api/doc-service adapter under F7.3; configure the actual issuer/client credentials only after the operator completes task 0.3. No real OAuth secret/client was provisioned.

- Đã bổ sung contract `ClientCredentialsTokenProvider` trung lập provider và HTTPX adapter gửi tham số RFC 8707 `resource`, hỗ trợ cấu hình rõ `client_secret_basic` hoặc `client_secret_post`, chuẩn hóa scope và cache theo resource + scopes đến trước ngưỡng hết hạn an toàn.
- Đã thêm cấu hình OAuth client do server sở hữu và tách `QUERY_API_RESOURCE_URL` khỏi `MCP_RESOURCE_URL`. Provider này không dùng bearer token của người dùng MCP.
- Đã viết test cho resource/scope, hai phương thức xác thực client, cache isolation, token ngắn hạn, lỗi endpoint và input không hợp lệ. Test **NOT RUN / DEFERRED**.
- Còn lại: wiring provider vào downstream query-api/doc-service adapter thuộc F7.3; chỉ cấu hình issuer/credential thật sau khi operator xác minh task 0.3. Không tạo OAuth client/secret thật.
