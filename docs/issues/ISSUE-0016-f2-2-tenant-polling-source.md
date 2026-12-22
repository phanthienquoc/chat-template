# ISSUE-0016 — F2.2 trusted tenant polling source
# ISSUE-0016 — F2.2 thiếu nguồn tenant tin cậy cho polling

- Status: DECIDED — implementation in progress / Đã quyết định — đang triển khai
- Affected task: F2.2 ACL metadata sync consumer
- Related: QA-0001, QA-0006, QA-0011, QA-0022, QA-0025, QA-0026, PR #55, #61, #62.

## Evidence / Bằng chứng

The shared `DocumentRepository.claim_outbox` contract is tenant-scoped and requires `tenant_id`, `event_type` and `worker_id`. The current Settings contract has no tenant-ID provider. PR #62 has a safe `TenantIdSource` protocol but no production provider/wiring.

Contract `DocumentRepository.claim_outbox` dùng tenant scope và yêu cầu `tenant_id`, `event_type`, `worker_id`. Settings hiện chưa có tenant-ID provider. PR #62 có protocol `TenantIdSource` an toàn nhưng chưa có provider/wiring production.

## Resolution / Cách xử lý

MVP uses an operator-controlled `ACL_SYNC_TENANT_IDS` allowlist supplied through deployment configuration. It is a process-start snapshot; tenant changes require a configuration update and worker rollout/restart. Empty or invalid configuration fails closed. No global tenant SQL, unscoped query, or payload-derived tenant discovery is allowed.

MVP dùng allowlist `ACL_SYNC_TENANT_IDS` do operator quản lý qua deployment configuration. Đây là snapshot tại process start; thay đổi tenant cần cập nhật cấu hình và rollout/restart worker. Cấu hình rỗng hoặc không hợp lệ phải fail-closed. Không cho phép global tenant SQL, truy vấn không scope hoặc discovery tenant từ payload.

## Handoff / Bàn giao

- I1 / PR #55: add typed shared Settings field only.
- I2 / PR #62: implement config-backed `TenantIdSource`, wire the ACL consumer, and add source tests for normalization, fail-closed behavior and tenant-only polling.
- I2 must preserve QA-0006 lease/fencing/revision behavior and QA-0011 event-type isolation.
- Keep ACL polling independent from ingest SQS worker lifecycle; no blocking dependency on the F3.4 message loop.

- I1 / PR #55: chỉ thêm field Settings dùng chung có kiểu.
- I2 / PR #62: triển khai `TenantIdSource` đọc config, wiring ACL consumer và thêm source tests cho normalization, fail-closed, tenant-only polling.
- I2 phải giữ lease/fencing/revision theo QA-0006 và event-type isolation theo QA-0011.
- ACL polling phải độc lập lifecycle SQS ingest worker; không tạo dependency blocking lên message loop F3.4.

All tests and execution-dependent validation remain **NOT RUN / DEFERRED**. No migration, CI, deployment or cloud operation is authorized by this issue.
