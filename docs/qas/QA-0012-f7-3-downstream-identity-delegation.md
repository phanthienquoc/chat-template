# QA-0012 — F7.3 downstream identity delegation contract
# QA-0012 — Hợp đồng ủy quyền identity downstream F7.3

- **Status / Trạng thái:** DECISION RECORDED — implementation handoff ready / ĐÃ CHỐT — sẵn sàng bàn giao implementation
- **Date / Ngày:** 2026-12-22
- **Reviewed master / Master đã rà soát:** `b56f5f76308be78e1dbf76d95aaea6645f508909`
- **Related PR / PR liên quan:** [#34](https://github.com/phanthienquoc/chat-template/pull/34)

## Decision / Quyết định

Use **server-owned OAuth Client Credentials bearer + a separately signed, short-lived end-user identity assertion**. The service bearer authenticates the MCP workload; the assertion conveys the already-verified inbound `TenantContext`. Query-api requires both. Never forward the incoming user's bearer. Never trust unsigned tenant/principal headers. Do not choose RFC 8693 token exchange because issuer support is not established and it is not needed for this MVP contract.

Dùng **OAuth Client Credentials bearer do server sở hữu + assertion identity end-user riêng có chữ ký, thời hạn ngắn**. Service bearer xác thực workload MCP; assertion truyền `TenantContext` inbound đã verify. Query-api bắt buộc cả hai. Không forward bearer user và không tin tenant/principal header không chữ ký. Không chọn RFC 8693 vì chưa xác nhận issuer hỗ trợ và MVP không cần phụ thuộc tính năng này.

## Request and assertion / Request và assertion

MCP sends:
- `Authorization: Bearer <service_access_token>`, obtained by PR #34 with `resource=QUERY_API_RESOURCE_URL` and service scope `rag:query`.
- `X-RAG-Identity-Assertion: <signed_jwt>`, minted only after inbound JWT verification and MCP scope check.

MCP gửi:
- `Authorization: Bearer <service_access_token>`, lấy qua PR #34 với `resource=QUERY_API_RESOURCE_URL` và service scope `rag:query`.
- `X-RAG-Identity-Assertion: <signed_jwt>`, chỉ ký sau khi inbound JWT đã verify và scope MCP đã kiểm tra.

Assertion is compact JWT, RS256, protected `typ=rag-identity+jwt`, mandatory `kid`. Required claims: fixed configured MCP `iss`; exact canonical query-api `aud=QUERY_API_RESOURCE_URL`; verified inbound `sub`, `tenant_id`; allowlisted user `scope` copied only from verified TenantContext; `iat`, `nbf`, `exp` with lifetime <=60 seconds and verifier clock tolerance <=5 seconds; random >=128-bit `jti`; `act.sub` identifying MCP service. MCP alone holds private signing key; query-api gets a dedicated delegation JWKS/public key set, distinct from OAuth issuer JWKS and client secret.

Assertion là JWT compact, RS256, protected `typ=rag-identity+jwt`, bắt buộc `kid`. Claims bắt buộc: `iss` MCP cố định theo config; `aud=QUERY_API_RESOURCE_URL` chính xác; `sub`, `tenant_id` từ inbound context đã verify; `scope` user allowlist chỉ copy từ TenantContext đã verify; `iat`, `nbf`, `exp` lifetime tối đa 60 giây, clock tolerance verifier tối đa 5 giây; `jti` ngẫu nhiên >=128 bit; `act.sub` định danh MCP service. Chỉ MCP giữ private key; query-api nhận delegation JWKS/public key riêng, khác OAuth issuer JWKS và client secret.

Do not include groups or acl_version; query-api resolves current groups and ACL epoch from doc-service and preserves the authoritative ACL post-check. User scopes in the assertion and machine scope `rag:query` are checked independently.

Không đưa groups hoặc acl_version; query-api resolve groups và ACL epoch mới nhất từ doc-service, giữ authoritative ACL post-check. User scope trong assertion và machine scope `rag:query` phải kiểm tra độc lập.

## Query-api validation / Xác thực query-api

1. Verify service bearer issuer, signature, exact query-api audience/resource, expiry, client identity and `rag:query` scope.
2. Verify assertion using only dedicated delegation JWKS; require RS256, typ, kid, exact issuer/audience, actor, required claims, valid time window and non-empty identity/user scope.
3. Enforce one-time `jti` via atomic Redis `SET NX EX`, keyed by issuer+jti and expiring through assertion exp + tolerance. Duplicate jti => reject; replay-store outage => fail-closed 503.
4. Build TenantContext from verified assertion only: issuer=assertion issuer, subject=sub, tenant_id=tenant_id, audience=query-api resource, scopes=assertion scopes, groups empty, acl_version=0. Then existing live ACL/group resolution and post-check remain authoritative.
5. Key rotation allows overlapping current/next public keys by kid; unknown kid fails closed. Missing signer config means no production F7.3 startup; no unsigned fallback. Never log token/assertion/private key/secret.

1. Verify service bearer: issuer, signature, audience query-api chính xác, expiry, client identity và scope `rag:query`.
2. Verify assertion chỉ bằng delegation JWKS riêng; bắt buộc RS256, typ, kid, issuer/audience chính xác, actor, claims, thời hạn hợp lệ và identity/user scope không rỗng.
3. Chống replay một lần bằng Redis atomic `SET NX EX`, key issuer+jti, hết hạn sau exp + tolerance. jti trùng => từ chối; replay-store outage => fail-closed 503.
4. Chỉ dựng TenantContext từ assertion đã verify: issuer=assertion issuer, subject=sub, tenant_id=tenant_id, audience=query-api resource, scopes=assertion scopes, groups rỗng, acl_version=0. Live ACL/group resolution và post-check hiện tại vẫn authoritative.
5. Key rotation cho phép public key hiện tại/kế tiếp đồng thời theo kid; kid lạ fail-closed. Thiếu signer config thì F7.3 production không startup; không fallback unsigned. Không log token/assertion/private key/secret.

## Ownership and acceptance / Ownership và nghiệm thu

Implementer 1 (odd F7.3) owns auth contracts, MCP assertion signer, query-api verifier/dual-auth dependency, settings, outbound headers and test source. Keep PR #34 Client Credentials as machine-auth layer. Implementer 2 owns no auth delegation paths; continue F5.4, F3.4, F2.2, F2.4 and independent even tasks from QA-0011.

Implementer 1 (F7.3 task lẻ) sở hữu auth contract, MCP assertion signer, query-api verifier/dual-auth dependency, settings, outbound headers và test source. Giữ Client Credentials PR #34 làm machine-auth layer. Implementer 2 không sở hữu auth delegation; tiếp tục F5.4, F3.4, F2.2, F2.4 và task chẵn độc lập theo QA-0011.

Author tests for dual-auth, either credential missing, issuer/audience/actor/alg/kid mismatch, expiry/not-before/overlong lifetime, missing scope, replay, replay-store outage, key rotation, tampering and proof user bearer is never forwarded. Tests/runtime remain **NOT RUN / DEFERRED**.
Viết test source cho dual-auth, thiếu một credential, sai issuer/audience/actor/alg/kid, expiry/nbf/lifetime, thiếu scope, replay, replay-store outage, key rotation, tampering và chứng minh bearer user không được forward. Tests/runtime vẫn **NOT RUN / DEFERRED**.
