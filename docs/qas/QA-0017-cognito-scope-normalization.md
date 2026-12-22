# QA-0017 — Cognito custom-scope normalization for F7.3/F9.2
# QA-0017 — Chuẩn hóa custom scope Cognito cho F7.3/F9.2

- **Status / Trạng thái:** DECISION REQUIRED / CẦN QUYẾT ĐỊNH
- **Date / Ngày:** 2026-12-22
- **Owners / Phụ trách:** Solution Architect; Implementer 1 implements the approved mapping
- **Related / Liên quan:** QA-0012, ADR-0001 §5, ISSUE-0004, ISSUE-0005, PR #44, PR #41

## Evidence / Bằng chứng

QA-0012 defines the canonical machine scope as `rag:query`; the current Client Credentials provider requests `rag:query`, and the query-api service-token verifier requires `rag:query`. The architecture plan also names user scopes `rag:read`, `pdf:search`, and `csv:sql`.

AWS Cognito User Pool custom scopes are emitted in access tokens as `resourceServerIdentifier/scopeName`. For resource servers `rag`, `pdf`, and `csv`, the corresponding Cognito values are `rag/query`, `rag/read`, `pdf/search`, and `csv/sql`, not the colon-delimited canonical names. Cognito client-credentials app clients must have a client secret and use the client-credentials grant as their only allowed OAuth flow.

Public AWS references:
- https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html
- https://docs.aws.amazon.com/cognito/latest/developerguide/federation-endpoints-oauth-grants.html
- https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_CreateResourceServer.html

## Impact / Ảnh hưởng

If the current F7.3 code sends/requires `rag:query` unchanged against Cognito, the token endpoint may reject the scope or return a slash-form scope that the query-api verifier rejects. The same mismatch applies to user scopes copied into the identity assertion. Therefore the Cognito resource server/app-client portion of F9.2 and Cognito-specific F7.3 interoperability cannot be accepted by source inspection alone.

## Decision requested / Yêu cầu SA quyết định

Choose one canonical contract:

1. **Provider-specific normalization (recommended):** keep QA-0012's provider-neutral colon-delimited internal scopes; define an explicit Cognito mapping at the OAuth adapter/verifier boundary (`rag:query` ↔ `rag/query`, `rag:read` ↔ `rag/read`, `pdf:search` ↔ `pdf/search`, `csv:sql` ↔ `csv/sql`). The mapping must be exact, reversible where needed, and reject unknown scopes.
2. **Slash-form canonical scopes:** amend QA-0012 and all token-provider/verifier/identity-assertion contracts to use Cognito's slash form across providers.
3. **Issuer fallback:** keep colon-form scopes and require the documented Keycloak alternative if Cognito cannot preserve the canonical scope contract.

Please record the decision in the next SA cycle and identify the exact scope strings for PKCE user access and MCP Client Credentials. Do not let this question block independent RDS/S3/SQS/ECR/Secrets Manager CDK source work.

## Current action / Hành động hiện tại

No production issuer/client/secret was provisioned and no Cognito API call was made. Do not claim RFC 8707 or scope interoperability verified. Tests and runtime checks remain NOT RUN / DEFERRED.
