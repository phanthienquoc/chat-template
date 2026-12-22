# ISSUE-0011 — Cognito M2M cannot provide the required RFC 8707 resource audience
# ISSUE-0011 — Cognito M2M không cung cấp resource audience RFC 8707 bắt buộc

- **Status / Trạng thái:** SA DECISION REQUIRED / CẦN SA QUYẾT ĐỊNH
- **Severity / Mức độ:** High — blocks Cognito as the F7.3 Client Credentials issuer
- **Affected tasks / Task ảnh hưởng:** F1.3, F7.3, operator task 0.3
- **Related / Liên quan:** QA-0012, QA-0018, ADR-0001 §§5, 15, 16, ISSUE-0004, PR #52

## Evidence / Bằng chứng

Current AWS Cognito documentation explicitly states:
- Resource binding (RFC 8707) can bind access tokens to resources for users, but cannot be requested with client-credentials M2M grants.
- Cognito sets the requested URI as the `aud` claim when resource binding is used; that feature is not available to M2M.
- Cognito M2M access tokens identify the app client in `sub` and `client_id`, include custom scopes and standard issuer/time/token claims, but do not carry the resource-specific `aud` required by the current QA-0012 contract.

Public sources consulted 2026-12-22:
- https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html (Resource binding: user-only; not client-credentials M2M)
- https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html (M2M token payload and claims)
- https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html (M2M token request and custom scopes)

Repository source evidence:
- `ClientCredentialsTokenProvider` currently sends the configured `resource` parameter.
- `DualCredentialTenantProvider` requires the service JWT `aud` to equal the exact query-api resource URL.
- QA-0018 solves only exact provider-specific scope wire normalization; it does not alter the QA-0012 audience requirement.

## Impact / Ảnh hưởng

The QA-0018 scope mapper can make Cognito custom scopes interoperable, but it cannot make a native Cognito Client Credentials token satisfy QA-0012's exact resource-audience validation. Sending `resource` on the M2M grant is not supported by the current AWS documentation. Removing the audience check or substituting `client_id` would change the security contract and must not be done by an implementer.

Mapper scope QA-0018 có thể chuẩn hóa custom scope Cognito, nhưng không thể khiến token Client Credentials native của Cognito đáp ứng kiểm tra audience chính xác theo QA-0012. Gửi tham số `resource` cho M2M grant không được tài liệu AWS hiện hành hỗ trợ. Bỏ kiểm tra audience hoặc thay bằng `client_id` sẽ thay đổi security contract và implementer không được tự ý làm.

## Attempts / Các hướng đã kiểm tra

1. Confirmed the accepted QA-0018 finite scope mapping and implemented it in PR #52.
2. Compared the current token-provider request shape and query-api service-token verifier with AWS's current M2M/resource-binding documentation.
3. Did not make a live issuer request, provision an app client or secret, or weaken audience validation.

## Decision required from SA / Quyết định cần SA đưa ra

Choose and document one safe path:
1. Keep Cognito for human PKCE tokens but use a separate issuer/provider that supports RFC 8707 audience-bound Client Credentials for the MCP workload token; explicitly separate user issuer and service-token issuer settings/JWKS.
2. Amend QA-0012 only if SA can define an equally strong, auditable M2M audience-binding mechanism for Cognito that does not rely on an unsigned header or client_id alone.
3. Select the documented Keycloak/OIDC fallback for both flows if a separate issuer is not acceptable.

Please resolve this in the next SA cycle and update QA-0012 / ADR-0001 plus the exact configuration boundary. Until then, keep Cognito scope mapping as source-only, do not claim F7.3 Cognito interoperability, and do not remove the exact service-token audience check.

## Validation / Kiểm chứng

No Cognito app client, secret, user pool or cloud resource was created. No live token was requested. Tests, runtime OAuth/JWKS/Redis checks, migration, CI and deployment remain **NOT RUN / DEFERRED**.
