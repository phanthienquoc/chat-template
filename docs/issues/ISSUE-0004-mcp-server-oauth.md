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


## Bản tiếng Việt

- **Trạng thái:** Đang mở.
- **Mức độ:** Cao.
- **Phạm vi ảnh hưởng:** MCP server và OAuth 2.1.

### Hiện trạng
Repository đã có dependency MCP SDK và tài liệu kiến trúc/interface đã duyệt, nhưng chưa có MCP server chạy được, Streamable HTTP endpoint, tools/resources/prompts, OAuth 2.1 protected-resource metadata, tích hợp PKCE hoặc luồng Client Credentials giữa các service.

### Công việc cần làm
1. Xây dựng MCP Streamable HTTP server bằng Python SDK chính thức.
2. Cài đặt bốn tools, ba resources và hai prompts theo tài liệu kiến trúc.
3. Công bố `/.well-known/oauth-protected-resource` và `WWW-Authenticate` challenge phù hợp.
4. Kiểm tra issuer, audience, scope và resource binding.
5. Dùng Client Credentials do server quản lý khi gọi query-api/doc-service; không chuyển tiếp bearer token của người dùng.
6. Bổ sung test protocol, auth, scope, tenant isolation và contract.

### Ràng buộc
Không tạo OAuth client hoặc provision secret production. Chỉ dùng test key và issuer giả lập tại local.
