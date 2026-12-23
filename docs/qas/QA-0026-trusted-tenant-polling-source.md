# QA-0026 — Trusted tenant source for tenant-scoped ACL outbox polling
# QA-0026 — Nguồn tenant tin cậy cho polling ACL outbox theo tenant

- Date / Ngày: 2026-12-22
- Status / Trạng thái: DECIDED — allowlisted deployment configuration for MVP / ĐÃ QUYẾT ĐỊNH — cấu hình allowlist từ deployment cho MVP
- Supersedes the open decision in the PR #62 copy of QA-0026. / Thay thế trạng thái cần quyết định trong bản QA-0026 trên PR #62.
- Related: QA-0001, QA-0006, QA-0011, QA-0022, QA-0025, ISSUE-0016, PR #55, #61, #62.

## Evidence / Bằng chứng

The shared repository deliberately requires tenant-scoped `claim_outbox(tenant_id, event_type, worker_id, ...)` under transaction-local RLS. QA-0011 says a trusted scheduler supplies tenant IDs. The current Settings contract has no tenant-ID source, and the repository has no tenant enumeration method. PR #62 implements the ACL processor/consumer against a `TenantIdSource` protocol but leaves production composition unwired.

Shared repository yêu cầu `claim_outbox(tenant_id, event_type, worker_id, ...)` theo tenant và RLS transaction-local. QA-0011 quy định scheduler tin cậy cung cấp tenant ID. Settings hiện tại chưa có nguồn tenant ID và repository không có API liệt kê tenant. PR #62 đã triển khai processor/consumer qua protocol `TenantIdSource` nhưng chưa wiring production.

## Decision / Quyết định

For the MVP, use **deployment-provided allowlisted tenant IDs** (option 2 from the escalation). Do not add a global tenant-enumeration query or a new cross-tenant repository method.

MVP sử dụng **danh sách tenant ID allowlist do deployment cung cấp** (phương án 2 trong escalation). Không thêm truy vấn liệt kê tenant toàn cục hoặc repository method cross-tenant mới.

- Add a typed setting `ACL_SYNC_TENANT_IDS` to the shared Settings contract. Values are operator-controlled configuration, never derived from SQS/outbox payloads, request data or Pinecone.
- The worker's `TenantIdSource` reads only this configuration and returns a normalized, duplicate-free tuple.
- Empty or malformed configuration fails closed: the ACL poller does not start polling and emits a configuration error; it must not fall back to unscoped SQL.
- Configuration is a process-start snapshot for this MVP. Tenant additions/removals require an approved configuration update and worker rollout/restart. Do not claim hot reload.
- Keep tenant-scoped repository calls and RLS unchanged. For future dynamic onboarding without restart, SA must approve a separate authenticated control-plane tenant registry/scheduler contract; that is out of scope here.

- Bổ sung setting có kiểu `ACL_SYNC_TENANT_IDS` vào Settings dùng chung. Giá trị do operator quản lý, không lấy từ payload SQS/outbox, request hoặc Pinecone.
- `TenantIdSource` của worker chỉ đọc cấu hình này và trả tuple đã chuẩn hóa, loại trùng.
- Cấu hình rỗng hoặc sai phải fail-closed: ACL poller không bắt đầu polling và báo lỗi cấu hình; không fallback sang SQL không scope.
- MVP dùng snapshot cấu hình tại thời điểm process start. Thêm/xóa tenant cần cập nhật cấu hình được duyệt và rollout/restart worker. Không tuyên bố hot reload.
- Giữ nguyên repository call theo tenant và RLS. Nếu sau này cần onboarding động không restart, SA phải duyệt contract control-plane tenant registry/scheduler có xác thực riêng; hiện ngoài phạm vi.

## Ownership and acceptance / Phân công và nghiệm thu

- **I1 / PR #55:** add only the typed `acl_sync_tenant_ids` Settings field and parsing/validation contract in `packages/rag-contracts/rag_contracts/settings.py`; no ACL worker edits.
- **I2 / PR #62:** implement the concrete configuration-backed `TenantIdSource`, wire it into the ACL consumer composition, and keep ACL polling lifecycle separate from the existing SQS ingest worker loop. Do not add global SQL or edit shared Settings.
- **I2 / PR #62:** keep the current exact manifest scope, event-type claim, owner/fencing checks, lease/revision revalidation and no-ack-on-failure behavior.
- Acceptance: source tests for normalized allowlist, empty/malformed fail-closed behavior, configured tenant-only polling, no payload-derived tenant and independent consumer lifecycle. Document that tenant changes require restart/rollout.
- F2.2 remains IN PROGRESS until production composition and all source acceptance criteria are present. Runtime acceptance remains deferred.

- **I1 / PR #55:** chỉ bổ sung field Settings có kiểu `acl_sync_tenant_ids` và contract parse/validate tại `packages/rag-contracts/rag_contracts/settings.py`; không sửa ACL worker.
- **I2 / PR #62:** triển khai `TenantIdSource` cụ thể đọc từ configuration, wiring vào composition của ACL consumer và giữ lifecycle polling ACL tách biệt với vòng lặp SQS ingest hiện tại. Không thêm global SQL hoặc sửa shared Settings.
- **I2 / PR #62:** giữ nguyên exact manifest scope, claim theo event type, owner/fencing checks, lease/revision revalidation và không ACK khi lỗi.
- Nghiệm thu: source tests cho allowlist normalization, fail-closed khi rỗng/sai, chỉ poll tenant đã cấu hình, không lấy tenant từ payload và lifecycle consumer độc lập. Ghi rõ đổi tenant cần restart/rollout.
- F2.2 vẫn IN PROGRESS cho đến khi production composition và các tiêu chí source được đáp ứng. Runtime acceptance vẫn deferred.

## Validation / Xác minh

Tests, lint, type-check, builds, migrations, CI, deployments and cloud operations remain **NOT RUN / DEFERRED**. This decision authorizes source implementation only; it does not authorize runtime validation or schedule/workflow changes.

Tests, lint, type-check, builds, migrations, CI, deployment và cloud operations vẫn **NOT RUN / DEFERRED**. Quyết định này chỉ cho phép triển khai source; không cho phép runtime validation hoặc thay đổi schedule/workflow.
