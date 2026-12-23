# ISSUE-0013 — Cognito M2M lacks RFC 8707 resource-bound audience
# ISSUE-0013 — Cognito M2M thiếu audience gắn resource theo RFC 8707

- **Status:** Open — source design decision recorded; operator configuration pending
- **Severity:** High
- **Affected tasks:** F1.3, F7.3, task 0.3
- **Related:** QA-0012, QA-0018, QA-0021, PR #52

## Observation / Quan sát

Amazon Cognito's current developer guide states that resource binding (RFC 8707) is available for user access tokens but cannot be requested with client-credentials M2M grants. Cognito M2M supports custom resource-server scopes, but this does not satisfy the exact resource-specific `aud` requirement in the approved downstream service-token contract.

Tài liệu Amazon Cognito hiện tại ghi rõ resource binding (RFC 8707) có cho user access token nhưng không thể request với client-credentials M2M. Cognito M2M hỗ trợ custom scope của resource server, nhưng điều này không đáp ứng yêu cầu `aud` resource-specific chính xác trong contract service-token downstream đã duyệt.

Sources reviewed 2026-12-22:
- [AWS — Scopes, M2M, and resource servers](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html)
- [AWS — Token endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html)

## Decision / Quyết định

Cognito remains an inbound human-user issuer candidate only. Use a separate resource-capable generic OIDC issuer (Keycloak-compatible) for MCP-to-query-api Client Credentials. Keep exact audience validation; never downgrade to issuer/client_id/sub/scope-only acceptance. Keep canonical scopes and apply QA-0018 Cognito mapping only at inbound Cognito user-token boundaries.

Cognito chỉ còn là ứng viên issuer inbound cho user. Dùng generic OIDC issuer riêng có resource audience (tương thích Keycloak) cho Client Credentials MCP→query-api. Giữ exact audience validation; không hạ xuống chỉ issuer/client_id/sub/scope. Giữ canonical scope và chỉ áp dụng mapper QA-0018 ở ranh giới inbound Cognito user-token.

## Required work / Công việc cần làm

1. I1: separate user issuer/JWKS and service-token issuer/JWKS settings; retain the provider-neutral token provider and signed identity assertion.
2. I1: add exact issuer/audience/client-actor/scope tests; remove Cognito M2M audience assumption from PR #52.
3. I2: consume only the shared downstream-auth header/client contract; do not create another token provider.
4. Operator task 0.3: confirm inbound Cognito user issuer/resource/audience and selected Keycloak-compatible M2M issuer/client/audience mapper. No production endpoint or secret is guessed.
5. F7.3 end-to-end acceptance still requires F7.2 concrete backend integration.

1. I1: tách config issuer/JWKS cho user và service-token; giữ token provider trung lập và signed identity assertion.
2. I1: thêm test exact issuer/audience/client-actor/scope; bỏ giả định Cognito M2M audience trong PR #52.
3. I2: chỉ dùng shared downstream-auth header/client contract; không tạo token provider thứ hai.
4. Operator task 0.3: xác nhận inbound Cognito user issuer/resource/audience và issuer/client/audience mapper Keycloak-compatible cho M2M. Không đoán endpoint hoặc secret production.
5. Nghiệm thu F7.3 end-to-end vẫn cần F7.2 concrete backend integration.

## Guardrails / Giới hạn

No live token requests, client provisioning, JWKS discovery, secrets, deployments or cloud operations were performed. All tests/build/static/runtime checks remain NOT RUN / DEFERRED.
