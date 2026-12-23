# QA-0018 — Cognito scope wire-format normalization and current PR reconciliation
# QA-0018 — Chuẩn hóa scope trên wire của Cognito và đối chiếu PR hiện tại

- Date / Ngày: 2026-12-22
- Status / Trạng thái: Accepted provider-adapter contract; Cognito issuer compatibility remains operator-gated / Chấp nhận hợp đồng adapter provider; tương thích issuer Cognito vẫn chờ operator
- Related / Liên quan: ADR-0001 §16; ISSUE-0004; PR #44, #42, #45, #46; QA-0017.

## 1. Decision / Quyết định

Keep the application-facing canonical scope vocabulary colon-delimited (for example, `rag:query`, `rag:documents:read`). Do not change internal authorization policy or identity-assertion claims to Cognito's custom-scope wire syntax.

For Cognito only, add an explicit provider adapter mapping between canonical internal scopes and Cognito custom scopes:
- canonical `rag:query` ↔ configured Cognito resource-server identifier `rag` + scope name `query`, serialized as `rag/query`;
- canonical `rag:documents:read` ↔ `rag/documents:read` only if that exact scope is configured in the Cognito resource server.
- Mapping must be an explicit, finite configuration table. Never replace colon with slash generically, infer the resource-server identifier, or accept an unknown prefix.
- Token request sends only mapped provider wire scopes. The verifier maps only exact configured provider scopes back to canonical scopes before authorization checks.
- Identity assertion scopes remain canonical and signed. The MCP-to-query API authorization contract remains provider-neutral.

Giữ vocabulary scope nội bộ dạng dấu hai chấm (ví dụ `rag:query`, `rag:documents:read`). Không thay policy authorization nội bộ hoặc claim của identity assertion theo cú pháp custom-scope của Cognito.

Chỉ với Cognito, bổ sung mapping tường minh giữa scope canonical và scope wire:
- `rag:query` ↔ resource-server identifier `rag`, scope name `query`, gửi thành `rag/query`;
- `rag:documents:read` ↔ `rag/documents:read` chỉ khi scope chính xác đó đã được cấu hình trong resource server Cognito.
- Mapping là bảng cấu hình hữu hạn; không thay colon bằng slash tổng quát, không tự suy luận resource-server identifier, không chấp nhận prefix chưa khai báo.
- Token request chỉ gửi scope đã map. Verifier chỉ map scope provider khớp chính xác về canonical trước khi authorization.
- Scope trong identity assertion vẫn canonical và được ký. Contract MCP-to-query API vẫn độc lập provider.

## 2. Failure behavior / Hành vi khi lỗi

Unknown or unmapped requested scope: fail startup/config validation or reject token acquisition with a typed configuration error; do not silently drop it. Unknown scope in a Cognito token: do not grant the corresponding canonical permission. Preserve other independently valid scopes only if the existing verifier contract permits partial scope sets; otherwise reject the token as today.

Scope yêu cầu không có mapping: fail cấu hình khi startup hoặc từ chối lấy token bằng lỗi cấu hình có kiểu; không âm thầm bỏ scope. Scope lạ trong token Cognito không được cấp quyền canonical tương ứng. Chỉ giữ các scope hợp lệ khác nếu contract verifier hiện tại cho phép tập scope một phần; nếu không, reject token như hiện tại.

## 3. Ownership / Phân công

- I1 (odd F1.3/F7.3): owns the provider-specific Cognito scope mapper and token-provider/verifier configuration. Add table-driven unit/contract test source. Do not modify I2 MCP capability backend.
- I2 (even F7.2): consumes only canonical scopes from the existing verified identity/auth port; must not parse Cognito wire scopes or add a second token provider.
- Operator task 0.3 still must verify the chosen Cognito issuer's RFC 8707 `resource` behavior, token audience, and exact configured resource-server scopes. This QA resolves source-level normalization only; it does not claim provider compatibility has been externally verified.

- I1 (task lẻ F1.3/F7.3): sở hữu mapper scope Cognito và cấu hình token-provider/verifier. Bổ sung test source dạng table-driven. Không sửa MCP capability backend của I2.
- I2 (task chẵn F7.2): chỉ dùng canonical scope từ auth port đã xác thực; không parse scope wire Cognito và không tạo token provider thứ hai.
- Operator vẫn phải xác minh issuer Cognito được chọn hỗ trợ RFC 8707 `resource`, audience token và resource-server scopes đã cấu hình. QA này chỉ giải quyết normalization ở source, không tuyên bố provider đã được xác minh bên ngoài.

## 4. Current PR reconciliation / Đối chiếu PR hiện tại

- PR #44 is the current I1 integrated auth/audit candidate, but its body records this scope question and says F7.2 backend remains unavailable. I1 must add the explicit mapper without changing canonical assertion scopes; preserve the audit wrapper and signed identity delegation.
- PR #42 remains F2.1/F2.3 candidate but its recorded base is older than the latest master used by PR #44/#45/#46. I1 must refresh only F2.1-owned paths and re-check the 28-method port/adapter parity, transaction/RLS and deletion replay guards.
- PR #45 is the latest described fresh-master F5.4 reapplication. Treat #38 as historical/source reference, not a second integration target. I2 continues #45 only.
- PR #46 is the current combined F9.1/F9.2 data-infrastructure candidate based on master `50ac0cf7323244612daddb29f892f177d4e8aa58`. Keep EKS, Cognito app-client/scope provisioning, Route53/ACM/domain and observability stack outside this PR until their explicit gates are resolved.

- PR #44 là candidate tích hợp auth/audit của I1 nhưng còn câu hỏi scope và backend F7.2 vẫn unavailable. I1 bổ sung mapper tường minh, giữ scope assertion canonical, audit wrapper và identity delegation.
- PR #42 vẫn là candidate F2.1/F2.3 nhưng base ghi nhận cũ hơn master dùng bởi #44/#45/#46. I1 refresh riêng source F2.1, kiểm tra parity đủ 28 method, transaction/RLS và deletion replay guards.
- PR #45 là candidate F5.4 fresh-master mới nhất theo mô tả; #38 chỉ giữ làm source reference, không phải integration target thứ hai. I2 chỉ tiếp tục #45.
- PR #46 là candidate hạ tầng gộp F9.1/F9.2 dựa trên master `50ac0cf7323244612daddb29f892f177d4e8aa58`. EKS, Cognito app-client/scope provisioning, Route53/ACM/domain và observability stack vẫn nằm ngoài PR này cho tới khi gate tương ứng được giải quyết.

## 5. Validation / Kiểm chứng

All tests, CDK synth/assertions, builds, lint, type checks, migrations, CI, deployment and cloud operations remain **NOT RUN / DEFERRED**. This decision is based on documented provider scope syntax and source contracts only; no live issuer call or token was used.

Tất cả tests, CDK synth/assertions, build, lint, type-check, migration, CI, deployment và cloud operations vẫn **NOT RUN / DEFERRED**. Quyết định dựa trên cú pháp scope đã được ghi nhận và source contract; không gọi issuer thật hoặc sử dụng token thật.
