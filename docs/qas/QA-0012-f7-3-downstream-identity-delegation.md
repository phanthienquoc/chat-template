# QA-0012 — F7.3 downstream identity delegation contract
# QA-0012 — Hợp đồng ủy quyền identity downstream F7.3

- **Status / Trạng thái:** OPEN — Solution Architect decision required / CẦN SA QUYẾT ĐỊNH
- **Date / Ngày:** 2026-12-22
- **Owner / Người phụ trách:** Implementer 1 (odd task F7.3)

## Context / Bối cảnh

ADR-0001 §5 requires the MCP server to use a server-owned OAuth 2.0 Client Credentials token for downstream query-api calls, with `resource=QUERY_API_RESOURCE_URL`, and explicitly forbids forwarding the inbound MCP user's bearer token. The current query-api public endpoint validates an end-user `TenantContext` (tenant, subject, scopes). A client-credentials token identifies the MCP service, not the end user.

The approved docs do not specify a cryptographically trusted way to convey the original tenant/principal authorization context to query-api while using only a server-owned downstream bearer token.

ADR-0001 §5 yêu cầu MCP server dùng Client Credentials token do server sở hữu khi gọi query-api, với `resource=QUERY_API_RESOURCE_URL`, đồng thời cấm chuyển tiếp bearer token của MCP user. Endpoint query-api hiện tại xác thực `TenantContext` của end user (tenant, subject, scopes). Client Credentials token chỉ định danh MCP service, không định danh end user.

Tài liệu đã duyệt chưa quy định cách truyền tenant/principal context có xác thực mật mã tới query-api trong khi downstream bearer chỉ là token của server.

## Evidence / Bằng chứng

- `services/query-api/rag_query_api/app.py` obtains the principal from the verified inbound bearer token dependency.
- `services/query-api/rag_query_api/main.py` configures the verifier against the inbound MCP resource audience.
- `services/mcp-server/rag_mcp_server/capabilities.py` currently has an `UnavailableMcpBackend`; F7.3 downstream adapter is not wired.
- ADR-0001 §5 defines server-owned Client Credentials and distinct resource audiences, but no delegation assertion, token exchange, signed identity envelope, or internal principal propagation contract.

## Decision required / Quyết định cần SA chốt

Choose the approved trust mechanism for F7.3:
1. OAuth Token Exchange / delegated token (RFC 8693 or issuer-specific equivalent) so query-api receives a downstream token bound to the end-user subject and tenant; or
2. Server-owned Client Credentials plus a separately signed, short-lived identity assertion (define signer, verifier, claims, audience, replay protection and trust boundary); or
3. A different documented architecture that preserves server-owned downstream credentials and authoritative tenant/principal authorization.

Please specify exact claims/headers, signing or exchange authority, audience, expiry/replay rules, and how query-api derives the effective `TenantContext`. Do not accept unsigned tenant/principal headers. Do not weaken ACL checks or forward the MCP user's bearer token.

Hãy chọn cơ chế tin cậy cho F7.3:
1. OAuth Token Exchange/ủy quyền delegated token (RFC 8693 hoặc tương đương theo issuer), để query-api nhận downstream token gắn với subject và tenant của end user; hoặc
2. Client Credentials do server sở hữu cộng assertion identity ngắn hạn có chữ ký riêng (chốt signer, verifier, claims, audience, replay protection và trust boundary); hoặc
3. Kiến trúc khác được tài liệu hóa, vẫn giữ server-owned downstream credential và authorization tenant/principal có thẩm quyền.

Đề nghị nêu claims/headers, authority ký hoặc exchange, audience, expiry/replay rules và cách query-api dựng `TenantContext`. Không chấp nhận tenant/principal header không chữ ký. Không hạ ACL hoặc chuyển tiếp bearer token MCP user.

## Current implementation boundary / Ranh giới implementation hiện tại

F1.3 provider-neutral token port/client/cache can proceed independently and is authored on PR #34. F7.3 HTTP backend wiring is held at the trust boundary above; no guessed identity propagation is implemented.

F1.3 provider-neutral token port/client/cache có thể tiếp tục độc lập và đã được viết trên PR #34. Wiring HTTP backend F7.3 tạm dừng tại ranh giới trust nêu trên; không tự suy diễn cơ chế truyền identity.
