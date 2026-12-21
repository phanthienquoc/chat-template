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
2. **Task 7.1 — Runtime wiring:** create a concrete configured `FastMCP.streamable_http_app()` entrypoint and manage the MCP SDK lifespan.
3. **Task 7.2:** implement the four approved tools, three resources and two prompts from the architecture document.
4. **Task 7.3:** call query-api/doc-service using server-owned credentials and never forward the end-user bearer token.
5. Add remaining protocol, auth, scope, tenant-isolation and contract tests; execute only in the later validation phase.

## Impact

The MCP service is not yet runnable end-to-end. The metadata/auth ASGI adapter is a code slice, not a completed MCP server. The missing authorization-server decision prevents a correct, configured Client Credentials implementation.

## Next action

Resolve task 0.3's authorization-server and Resource Indicators compatibility decision, then implement the generic/configured Client Credentials token provider and concrete MCP entrypoint. Continue independent tool/resource implementation without provisioning production credentials or touching production/cloud resources.

## Guardrails

- Use local test keys and stub issuer fixtures.
- Do not provision production OAuth clients or secrets.
- Do not forward user bearer tokens to downstream services.
- Unit-test execution remains **NOT RUN / DEFERRED**.
