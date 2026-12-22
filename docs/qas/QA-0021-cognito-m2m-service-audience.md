# QA-0021 — Cognito M2M resource audience and service-token issuer
# QA-0021 — Audience resource cho Cognito M2M và issuer service-token

- Date / Ngày: 2026-12-22
- Owner / Người hỏi: Implementer 1 (F1.3/F7.3)
- Status / Trạng thái: DECIDED — Cognito M2M is not the downstream service-token issuer / ĐÃ QUYẾT ĐỊNH — Cognito M2M không làm issuer service-token downstream
- Related: QA-0012, QA-0018, ISSUE-0004, ISSUE-0013, PR #52.

## Evidence / Bằng chứng

Current Amazon Cognito documentation explicitly states that RFC 8707 resource binding is available for user access tokens and cannot be requested with client-credentials M2M grants. Cognito M2M custom scopes remain supported, but scope mapping does not create the resource-specific `aud` required by QA-0012. See AWS documentation: [Scopes, M2M, and resource servers](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html) and [Token endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html). The restriction is explicit in the current docs reviewed on 2026-12-22.

Tài liệu Amazon Cognito hiện tại nêu rõ RFC 8707 resource binding chỉ áp dụng cho user access token và không thể request với client-credentials M2M. Cognito M2M vẫn hỗ trợ custom scope, nhưng scope mapper không tạo ra resource-specific `aud` mà QA-0012 yêu cầu. Xem tài liệu AWS: [Scopes, M2M, and resource servers](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html) và [Token endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html). Hạn chế này được ghi rõ trong tài liệu hiện hành đã kiểm tra ngày 22/12/2026.

## Decision / Quyết định

Keep Cognito available for inbound human-user OAuth only, subject to task 0.3 issuer verification. Do **not** use Cognito client-credentials M2M as the MCP-to-query-api service bearer while QA-0012 requires an exact query-api resource audience.

Use a separate resource-capable OIDC issuer for the server-owned downstream service token. The approved default implementation target is the existing Keycloak-compatible generic OIDC provider path, configured with a dedicated confidential client, explicit query-api audience mapper, and least-privilege service scope `rag:query`. Keep provider-neutral Client Credentials interfaces. Do not weaken audience validation to `client_id`, `sub`, issuer-only or scope-only checks.

Giữ Cognito cho inbound OAuth của người dùng, phụ thuộc xác minh issuer tại task 0.3. **Không dùng Cognito client-credentials M2M làm service bearer MCP→query-api** khi QA-0012 yêu cầu audience resource chính xác của query-api.

Dùng OIDC issuer riêng có hỗ trợ resource-capable service token cho downstream. Default implementation target đã duyệt là generic OIDC provider tương thích Keycloak hiện có, cấu hình confidential client riêng, explicit query-api audience mapper và service scope tối thiểu `rag:query`. Giữ Client Credentials interface trung lập provider. Không hạ audience validation xuống `client_id`, `sub`, chỉ issuer hoặc chỉ scope.

## Contract / Contract

- Separate inbound-user issuer/JWKS configuration from downstream service-token issuer/JWKS configuration.
- Downstream service token must validate exact configured issuer, exact query-api audience, expiry/not-before, allowed client actor and canonical `rag:query` scope.
- The RS256 user identity assertion remains separate and follows QA-0012: exact MCP issuer, query-api audience, verified subject/tenant/allowlisted user scopes, <=60s lifetime, jti replay protection.
- Query-api requires both credentials. Service token authenticates workload; assertion authenticates delegated user context.
- Cognito scope normalization in QA-0018 remains valid for Cognito inbound user tokens only. Do not apply it to the Keycloak service-token verifier.
- Task 0.3 now asks the operator to confirm the inbound Cognito user issuer/audience/resource behavior and the selected Keycloak-compatible service-token issuer/client/audience mapper configuration. No production URL, secret or client ID is invented.

- Cấu hình issuer/JWKS inbound user phải tách khỏi issuer/JWKS service-token downstream.
- Service token downstream phải verify exact issuer đã cấu hình, exact query-api audience, expiry/not-before, client actor được phép và canonical scope `rag:query`.
- RS256 user identity assertion vẫn tách riêng và theo QA-0012: MCP issuer chính xác, query-api audience, subject/tenant/user scope allowlist đã verify, lifetime <=60 giây, jti replay protection.
- Query-api bắt buộc cả hai credential. Service token xác thực workload; assertion xác thực user context được ủy quyền.
- Cognito scope normalization QA-0018 chỉ còn áp dụng cho Cognito inbound user token. Không áp dụng cho Keycloak service-token verifier.
- Task 0.3 chuyển thành yêu cầu operator xác nhận inbound Cognito user issuer/audience/resource và cấu hình Keycloak-compatible service-token issuer/client/audience mapper. Không tự tạo production URL, secret hoặc client ID.

## Handoff / Bàn giao

I1 updates PR #52: retain Cognito mapper for inbound user JWTs; remove/disable the Cognito M2M resource-audience assumption and any service-token verification path that relies on Cognito to provide the missing `aud`. Add separate service-token issuer settings/verifier and tests for exact audience, issuer, client actor and scope. Preserve the dual-credential contract and signed identity assertion.

I1 cập nhật PR #52: giữ Cognito mapper cho inbound user JWT; loại bỏ/tắt giả định Cognito M2M có resource audience và mọi service-token verifier dựa vào Cognito để cung cấp `aud` đang thiếu. Thêm config/verifier issuer service-token riêng và test exact audience, issuer, client actor, scope. Giữ dual-credential contract và signed identity assertion.

I2 consumes the same downstream-auth client/header contract; no token provider or issuer-specific parsing is implemented by I2. F7.3 remains incomplete until the F7.2 concrete backend consumes the auth port.

I2 dùng cùng downstream-auth client/header contract; không tự implement token provider hoặc issuer-specific parsing. F7.3 vẫn chưa complete cho tới khi concrete backend F7.2 sử dụng auth port.

## Validation / Kiểm chứng

All tests, issuer discovery, token requests, JWKS/Redis checks, migrations, builds and runtime validation remain NOT RUN / DEFERRED. No live Cognito/Keycloak resources or credentials were provisioned.
