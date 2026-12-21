# ISSUE-0004 — MCP server and OAuth protected-resource flow not implemented

- **Status:** Open
- **Severity:** High
- **Affected area:** F7 MCP server and OAuth 2.1

## Observation

The repository has the MCP SDK dependency and the approved product/interface documents, but the runnable MCP server, Streamable HTTP endpoint, tools/resources/prompts, OAuth 2.1 protected-resource metadata, PKCE flow integration and service-to-service Client Credentials call path are not implemented yet.

## Required work

1. Implement Streamable HTTP MCP server with the official Python MCP SDK.
2. Add the four approved tools, three resources and two prompts from the architecture document.
3. Publish `/.well-known/oauth-protected-resource` metadata and correct `WWW-Authenticate` challenges.
4. Validate issuer, audience, scope and resource binding.
5. Use server-owned Client Credentials when calling query-api/doc-service; never forward the end-user bearer token.
6. Add protocol, auth, scope, tenant isolation and contract tests.

## Guardrails

No production OAuth client or secret provisioning. Use local test keys and stub issuer fixtures.
