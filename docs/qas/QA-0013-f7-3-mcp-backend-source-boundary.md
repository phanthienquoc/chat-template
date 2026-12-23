# QA-0013 — F7.3 source boundary and MCP backend gap
# QA-0013 — Ranh giới source F7.3 và khoảng trống MCP backend

- Date / Ngày: 2026-12-22
- Status / Trạng thái: SOURCE-ONLY BOUNDARY ACCEPTED; concrete backend BLOCKED pending versioned downstream contracts / CHẤP NHẬN RANH GIỚI SOURCE-ONLY; backend cụ thể BLOCKED chờ downstream contract có version
- Scope / Phạm vi: F1.3, F7.2, F7.3

## 1. Evidence reviewed / Bằng chứng đã rà soát

PR [#35](https://github.com/phanthienquoc/chat-template/pull/35) is a fresh-master branch at 29 commits ahead / 0 behind master `321ed2ce2c9e52003948bf43db064cdcb6d62ec7`. Its changed paths add the Client Credentials provider, RS256 identity assertion signer/verifier, MCP outbound auth header builder, query-api dual-auth validation, settings and authored unit tests.

The PR description explicitly states that the MCP capability registry still uses `UnavailableMcpBackend`. The current query-api exposes only `POST /v1/query`; approved PDF/CSV resource and tool endpoint mapping is not identified in the PR. No runtime validation was performed.

PR #35 là branch mới từ master, có 29 commit ahead / 0 behind master `321ed2ce2c9e52003948bf43db064cdcb6d62ec7`. Các path thay đổi bổ sung Client Credentials provider, signer/verifier assertion RS256, MCP outbound auth header builder, query-api dual-auth validation, settings và unit-test source.

Mô tả PR xác nhận capability registry của MCP vẫn dùng `UnavailableMcpBackend`. Query-api hiện chỉ có `POST /v1/query`; PR chưa xác định mapping endpoint đã được duyệt cho PDF/CSV resources và tools. Không chạy runtime validation.

## 2. Decision / Quyết định

Split the work into independently reviewable slices:

- **F1.3 + F7.3-auth (Implementer 1 / odd):** PR #35 is the active source candidate for provider-neutral Client Credentials and dual-credential identity delegation. Keep the QA-0012 security contract unchanged. Do not mark F7.3 complete while the concrete backend is unavailable.
- **F7.2 capability/backend (Implementer 2 / even):** own the MCP capability registry and concrete backend only after mapping each approved tool/resource/prompt to an existing documented downstream contract. Preserve the approved count of four tools, three resources and two prompts. Do not invent HTTP routes, request DTOs or resource URI templates.
- Until the endpoint mapping is found in approved repository materials, implementer 2 may complete only registry-level typed interfaces, capability metadata, fail-closed behavior and contract-test source that do not encode guessed routes. Continue F5.4 as the next primary even task in parallel.

Tách thành các phần có thể review độc lập:

- **F1.3 + F7.3-auth (Implementer 1 / task lẻ):** PR #35 là source candidate hiện hành cho Client Credentials provider trung lập và identity delegation hai credential. Giữ nguyên contract bảo mật QA-0012. Không đánh dấu F7.3 hoàn tất khi backend cụ thể vẫn unavailable.
- **F7.2 capability/backend (Implementer 2 / task chẵn):** sở hữu MCP capability registry và backend cụ thể, nhưng chỉ mapping tool/resource/prompt đã duyệt tới downstream contract có tài liệu. Giữ số lượng bốn tools, ba resources và hai prompts. Không tự tạo HTTP route, request DTO hoặc resource URI template.
- Cho tới khi tìm thấy mapping endpoint trong tài liệu repository đã duyệt, I2 chỉ được hoàn thiện typed interface ở registry, capability metadata, fail-closed behavior và contract-test source không mã hóa route phỏng đoán. Tiếp tục F5.4 là task chẵn ưu tiên song song.

## 3. Acceptance criteria / Tiêu chí nghiệm thu

**PR #35 / F1.3 + F7.3-auth**
- Both credentials are mandatory and independently validated.
- Identity assertion uses dedicated trust keys, exact issuer/audience/actor, short lifetime and one-time jti replay protection.
- No inbound end-user bearer is forwarded downstream.
- Missing signer/verifier/replay configuration fails closed; secrets and assertions are never logged.
- Auth test source covers missing/invalid credentials, replay, outage, rotation and tampering.

**F7.2 / concrete MCP backend**
- Every tool/resource/prompt has a documented name, description, input/output schema, scope, tenant derivation and downstream operation.
- Query calls map only to the existing documented `POST /v1/query` contract.
- PDF/CSV operations are implemented only when their exact doc-service routes/DTOs/resource identifiers are located in approved interface docs or explicitly accepted by SA.
- Capability registry must not advertise an operation backed by `UnavailableMcpBackend`; fail closed rather than return a fake success.
- Tests are authored for registration, auth propagation, tenant isolation, schema validation and downstream error mapping.

**PR #35 / F1.3 + F7.3-auth**
- Bắt buộc cả hai credential và xác thực độc lập.
- Assertion dùng trust key riêng, issuer/audience/actor chính xác, lifetime ngắn và replay protection jti một lần.
- Không forward bearer của end-user.
- Thiếu cấu hình signer/verifier/replay thì fail-closed; không log secret/assertion.
- Test source bao phủ thiếu/sai credential, replay, outage, key rotation và tampering.

**F7.2 / MCP backend cụ thể**
- Mỗi tool/resource/prompt có name, description, input/output schema, scope, cách xác định tenant và downstream operation được tài liệu hóa.
- Query chỉ map tới contract `POST /v1/query` đã tồn tại.
- PDF/CSV chỉ implement khi xác định được chính xác doc-service route/DTO/resource identifier trong interface docs đã duyệt hoặc được SA chấp thuận rõ ràng.
- Capability registry không quảng bá operation vẫn dùng `UnavailableMcpBackend`; fail-closed, không trả success giả.
- Viết test source cho registration, auth propagation, tenant isolation, schema validation và downstream error mapping.

## 4. Handoffs / Bàn giao

- I1: keep PR #35 focused on auth-owned paths; resolve any review findings there. Do not add guessed MCP resource routes to this PR.
- I2: continue F5.4 on query-api/provider-owned paths; separately prepare F7.2 registry/backend interfaces without touching I1 auth files or F2.1 repository paths. If approved endpoint specs cannot be located, record the exact missing spec and keep PDF/CSV backend unimplemented rather than guessing.
- SA: locate/confirm the approved F7.2 endpoint mapping in the repository architecture/interface documents before authorizing concrete PDF/CSV backend code.

- I1: giữ PR #35 tập trung vào auth-owned paths; xử lý review findings tại đó. Không thêm route MCP resource phỏng đoán vào PR này.
- I2: tiếp tục F5.4 trên query-api/provider-owned paths; chuẩn bị riêng registry/backend interfaces F7.2, không sửa auth files của I1 hoặc repository F2.1. Nếu không tìm thấy endpoint spec đã duyệt, ghi rõ spec còn thiếu và chưa implement PDF/CSV backend thay vì đoán.
- SA: tìm/xác nhận mapping endpoint F7.2 đã duyệt trong architecture/interface docs trước khi cho phép code backend PDF/CSV cụ thể.

## 5. Validation / Kiểm chứng

All tests, builds, lint, type checks, migrations, CI, deployments and cloud operations remain **NOT RUN / DEFERRED**. This is a source/contract coordination decision only.

Tất cả tests, build, lint, type-check, migration, CI, deployment và cloud operations vẫn **NOT RUN / DEFERRED**. Đây chỉ là quyết định điều phối source/contract.


## Source-level contract inventory / Kiểm kê contract ở cấp source

The existing master `services/mcp-server/rag_mcp_server/capabilities.py` already defines the backend port and approved capability surface:
- Tools: `search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`.
- Resource templates: `rag://docs/{doc_id}/metadata`, `rag://docs/{doc_id}/page/{page_number}`, `rag://csv/{dataset_id}/schema`.
- Prompts: `analyze_with_citations`, `reconcile_pdf_vs_csv`.
- Backend methods: `search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`, `get_document_metadata`, `get_document_page`, `get_csv_schema`.

Current `services/doc-service/rag_doc_service/app.py` exposes upload create/complete/status, ACL update, and internal ACL/access/ingest-context routes only. It does not expose source listing, document metadata/page, or CSV schema routes. Current query-api `POST /v1/query` accepts `QueryRequest(query, top_k, filters)` and returns SSE for a completed query; it is not a typed `McpSearchOutput` adapter contract. Therefore a concrete HTTP backend cannot be safely inferred from these routes alone.

Master hiện tại trong `services/mcp-server/rag_mcp_server/capabilities.py` đã định nghĩa backend port và capability surface được duyệt:
- Tools: `search_pdf_docs`, `query_csv_semantic`, `query_csv_sql`, `list_accessible_sources`.
- Resource templates: `rag://docs/{doc_id}/metadata`, `rag://docs/{doc_id}/page/{page_number}`, `rag://csv/{dataset_id}/schema`.
- Prompts: `analyze_with_citations`, `reconcile_pdf_vs_csv`.
- Backend methods gồm bảy method tương ứng được liệt kê ở trên.

`services/doc-service/rag_doc_service/app.py` hiện chỉ expose upload create/complete/status, ACL update và internal ACL/access/ingest-context. Chưa có route list source, document metadata/page hoặc CSV schema. Query-api `POST /v1/query` nhận `QueryRequest(query, top_k, filters)` và trả SSE cho query hoàn tất; đây không phải typed `McpSearchOutput` adapter contract. Vì vậy không thể suy ra an toàn một HTTP backend cụ thể chỉ từ các route hiện có.

**Binding implementation path / Đường triển khai bắt buộc:** I2 should implement a concrete backend only by adding/using explicitly typed downstream contracts that preserve the existing `McpBackend` method semantics. Keep tenant identity from verified assertion context, never accept tenant_id from MCP tool arguments. Doc-service metadata/page/list/schema routes must enforce the service credential and independently enforce tenant/document ACL; query operations must preserve the authoritative ACL post-check and return typed citations/items. If route DTOs are added, define them in shared rag-contracts first and keep request/response schemas versioned and bounded. Do not tunnel arbitrary method names through one generic untyped endpoint.

**Đường triển khai ràng buộc:** I2 chỉ implement backend cụ thể bằng downstream contract typed được bổ sung/sử dụng rõ ràng, giữ semantics của `McpBackend`. Tenant identity phải lấy từ assertion đã verify, không nhận tenant_id từ tool arguments. Doc-service routes metadata/page/list/schema phải enforce service credential và tự kiểm tra tenant/document ACL; query operations giữ authoritative ACL post-check và trả typed citations/items. Nếu bổ sung route DTO, định nghĩa trong shared rag-contracts trước, schema request/response có version và giới hạn kích thước. Không tunnel method name tùy ý qua một generic endpoint không typed.


## SA decision — scheduled run 10 / Quyết định SA — lượt chạy 10

The current source-only boundary is accepted: the typed capability registry/port and fail-closed unavailable backend may remain as the contract scaffold, but F7.2 is NOT COMPLETE and no concrete HTTP backend is authorized until versioned downstream request/response DTOs and route ownership are approved for PDF search, CSV semantic, CSV SQL, source listing, document metadata/page and CSV schema. The existing POST /v1/query SSE endpoint is not a typed substitute for the MCP method contracts.

Keep four tools, three resource templates and two prompts as metadata only. Do not return successful operation results while the backend is unavailable. Do not guess routes, DTOs, URI templates, SQL semantics, or tenant inputs. Tenant identity remains derived only from verified assertion context. The downstream contract must define scope, ACL enforcement, bounds, typed errors and service-bearer + RS256 assertion propagation. Shared DTOs belong in rag-contracts; doc-service/query-api own route implementation; I2 owns MCP adapter only after exact signatures are approved.

I2 is released from repeated F7.2 attempts and reassigned to SA second-pass source review #84 → #79 → #80. I1 retains P0 fresh-master reapplication of the 21 source paths from PR #85 head f228a60a21bdbfba67301b23f3800e86d4447708 onto master ed28799c3cd4ec1234269f171afffe8efcc5d693, excluding stale docs. All execution-dependent validation remains NOT RUN / DEFERRED.

Ranh giới source-only hiện tại được chấp nhận: typed capability registry/port và unavailable backend fail-closed được giữ làm contract scaffold, nhưng F7.2 CHƯA HOÀN TẤT và chưa được phép tạo HTTP backend cụ thể cho tới khi DTO request/response có version và owner route được duyệt cho PDF search, CSV semantic, CSV SQL, source listing, document metadata/page và CSV schema. POST /v1/query hiện tại trả SSE, không thay thế typed contract của MCP.

Giữ 4 tools, 3 resource templates và 2 prompts ở dạng metadata. Không trả kết quả thành công khi backend unavailable. Không tự đoán route, DTO, URI template, SQL semantics hoặc tenant input. Tenant chỉ lấy từ assertion context đã xác thực. Contract downstream phải định nghĩa scope, ACL, giới hạn, typed error và truyền service bearer + RS256 assertion. DTO dùng chung thuộc rag-contracts; doc-service/query-api sở hữu route; I2 chỉ sở hữu MCP adapter sau khi chữ ký chính xác được duyệt.

I2 được giải phóng khỏi việc thử F7.2 lặp lại và chuyển sang SA second-pass source review #84 → #79 → #80. I1 giữ P0 fresh-master reapplication 21 source paths từ PR #85 head f228a60a21bdbfba67301b23f3800e86d4447708 lên master ed28799c3cd4ec1234269f171afffe8efcc5d693, không mang theo docs cũ. Mọi validation phụ thuộc môi trường vẫn NOT RUN / DEFERRED.


## SA design resolution — QA-0031 / SA tự thiết kế và tháo blocker — QA-0031

**Decision / Quyết định:** The missing F7.2 downstream route/DTO design is now resolved by [QA-0031 — approved downstream HTTP contracts](QA-0031-f7-2-approved-downstream-http-contracts.md). QA-0031 is the binding versioned source contract for all seven existing `McpBackend` methods. The single MCP downstream boundary is query-api; MCP does not call doc-service directly. The document defines exact endpoint paths, typed DTOs, scopes, dual-credential identity, tenant provenance, ACL behavior, bounds, typed errors, ownership and implementation order.

**Status correction / Cập nhật trạng thái:** F7.2 is no longer blocked on an unspecified SA route/DTO decision. Source implementation may proceed strictly against QA-0031. F7.2 itself remains **NOT COMPLETE** until I1 publishes the shared DTO/query-api/doc-service dependency and I2 implements the MCP adapter, followed by SA source review and later runtime validation. Keep `UnavailableMcpBackend` fail-closed until the concrete adapter is fully wired and reviewed.

**Ownership / Phân công:** I1 owns shared DTOs, query-api routes/auth integration, doc-service internal routes and authoritative ACL enforcement. I2 owns only the concrete MCP HTTP backend adapter and its contract/unit test source, consuming I1's published exact DTO signatures. I2 must not modify I1-owned auth, DTO, query-api, doc-service, SQL, migration or storage paths. I1 must publish exact commit SHA and changed-path list before I2 starts adapter implementation.

**Security invariants / Bất biến bảo mật:** ADR-0001 §15 and QA-0012 remain binding: server-owned query-api Client Credentials bearer plus short-lived RS256 delegated identity assertion; both independently validated; replay protection fail-closed; tenant/principal only from verified assertion; never forward inbound user bearer; preserve live authoritative ACL checks. No guessed routes/DTOs remain necessary; no generic untyped RPC is allowed.

**Validation / Kiểm chứng:** This is an architecture/source contract decision only. Tests, lint, type-check, build, CI and runtime remain NOT RUN / DEFERRED. No production credentials, migrations, deployment or cloud operations.

**Tiếng Việt:** Blocker do thiếu quyết định route/DTO của SA đã được giải quyết tại QA-0031. I1 sở hữu DTO dùng chung, query-api, doc-service và ACL; I2 chỉ sở hữu MCP HTTP backend adapter cùng test source, dựa trên exact DTO SHA do I1 bàn giao. F7.2 được phép tiếp tục implementation theo contract, nhưng chưa hoàn tất cho tới khi có implementation, SA review và runtime validation. Giữ fail-closed; không forward user bearer; tenant/principal chỉ lấy từ assertion đã verify. Mọi validation phụ thuộc môi trường vẫn NOT RUN / DEFERRED.
