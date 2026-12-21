# QA-0004 — PR #24 shared DocumentRepository contract review
# QA-0004 — Rà soát hợp đồng DocumentRepository dùng chung của PR #24

- **Status / Trạng thái:** CHANGES REQUESTED for contract completeness; foundation may continue, but dependent F2.2/F2.4 integration must not assume missing operations / YÊU CẦU CHỈNH SỬA để hoàn thiện contract; có thể tiếp tục nền tảng nhưng tích hợp F2.2/F2.4 không được giả định các method còn thiếu
- **Owner / Phụ trách:** Solution Architect
- **Review date / Ngày review:** 2026-12-22
- **Source:** master `c1e2a249bfe3e4555a01789623dbd31cb64d021f`; PR #24 head `d7d2c04d6ea62aba384b9d0c1399b424f3459710`
- **PR:** https://github.com/phanthienquoc/chat-template/pull/24
- **Related:** F2.1, F2.2, F2.4, F3.4; ISSUE-0002, ISSUE-0006, ISSUE-0011; ADR-0001; QA-0001 and QA-0003

## Scope / Phạm vi

Reviewed PR #24 metadata and complete diff for the shared async repository port, migration 003, bilingual ISSUE-0002 and task-ledger additions. PR #24 is draft, based on current master, and GitHub reported mergeable=true at inspection. This is a contract/schema foundation only; no PostgreSQL adapter or production wiring is included.

Đã rà metadata và diff đầy đủ của PR #24 đối với shared async repository port, migration 003, ISSUE-0002 song ngữ và cập nhật task ledger. PR #24 đang draft, base trên master hiện tại và GitHub báo mergeable=true tại thời điểm kiểm tra. Đây chỉ là nền tảng contract/schema; chưa có PostgreSQL adapter hoặc production wiring.

## Findings / Phát hiện

### F2.1-QA-01 — Deletion lifecycle methods are missing from the shared port (HIGH)

PR #24 defines `get_deletion_progress()` but does not define the atomic operation required by PR #20 to authorize and transition a document to DELETING while incrementing tenant `acl_version` and creating/reusing the idempotent deletion operation. It also lacks an explicit method to persist each external deletion step and transition the operation to RETRYABLE/DELETED.

**Required change:** Add explicit repository contract methods (names may follow repository conventions) for:
1. atomic authorization + document state transition + tenant ACL epoch increment + idempotent deletion-operation creation/reuse;
2. atomic update of vector/CSV/object completion flags and last error/state;
3. final DELETED transition guarded on all required steps being complete.

Keep all state changes tenant-scoped and transactional. F2.4 coordinator must call these methods rather than implementing SQL or owning a second persistence abstraction.

PR #24 có `get_deletion_progress()` nhưng chưa định nghĩa thao tác nguyên tử mà PR #20 cần để authorize và chuyển document sang DELETING, đồng thời tăng tenant `acl_version` và tạo/tái sử dụng deletion operation idempotent. Cũng chưa có method tường minh để lưu từng bước xóa bên ngoài và chuyển operation sang RETRYABLE/DELETED.

**Yêu cầu:** Bổ sung method repository cho (1) authorize + đổi trạng thái document + tăng ACL epoch + tạo/reuse deletion operation trong một transaction; (2) cập nhật atomic các cờ vector/CSV/object và last error/state; (3) chỉ chuyển DELETED khi mọi bước bắt buộc hoàn tất. F2.4 coordinator gọi các method này, không tự viết SQL hoặc tạo persistence abstraction thứ hai.

### F2.1-QA-02 — Outbox dispatcher tenant boundary is underspecified (HIGH)

The port exposes `claim_outbox(limit)` and `mark_outbox_delivered(event_id)` without a tenant argument, while migration 003 forces tenant RLS using `app.tenant_id`. A normal tenant-scoped connection cannot claim pending rows across tenants. The contract must choose one explicit safe model:
- tenant-scoped polling with `tenant_id` supplied only by a trusted scheduler/tenant registry and transaction-local tenant context; or
- a dedicated, narrowly privileged dispatcher role/procedure that can claim cross-tenant outbox rows and returns only bounded event metadata, while consumers re-load authoritative tenant data under tenant context.

Do not remove FORCE RLS or grant broad application bypass. Document the selected model and ensure claim/lease semantics prevent two dispatchers from publishing the same event concurrently (e.g. transactional row claim with SKIP LOCKED and a bounded lease/attempt update).

Port khai báo `claim_outbox(limit)` và `mark_outbox_delivered(event_id)` không có tenant argument, trong khi migration 003 FORCE RLS theo `app.tenant_id`. Connection tenant-scoped thông thường không thể claim pending rows xuyên tenant. Contract phải chọn rõ một mô hình an toàn: polling theo tenant với tenant_id đến từ scheduler/tenant registry tin cậy và transaction-local context; hoặc dispatcher role/procedure có quyền giới hạn để claim outbox cross-tenant, chỉ trả metadata sự kiện giới hạn, consumer đọc lại dữ liệu authoritative trong tenant context.

Không bỏ FORCE RLS hoặc cấp bypass rộng cho application. Cần định nghĩa claim/lease để tránh hai dispatcher publish trùng event đồng thời (ví dụ row claim transaction dùng SKIP LOCKED và lease/attempt có giới hạn).

### F2.1-QA-03 — Contract test is currently structural, not behavioral (MEDIUM)

The added test verifies frozen dataclasses and migration text, but does not yet prove repository behavior, tenant isolation, atomicity, idempotency or compare-and-set semantics. This is acceptable for the contract-only slice, provided it is not presented as adapter acceptance.

Test hiện tại kiểm tra frozen dataclass và nội dung migration, chưa chứng minh behavior repository, tenant isolation, atomicity, idempotency hoặc compare-and-set. Điều này chấp nhận được với slice contract-only, miễn không được xem là nghiệm thu adapter.

## Handoff / Bàn giao

- **Implementer 1 (F2.1):** address QA-01 and QA-02 in PR #24 before treating the port as frozen; then implement PostgreSQL adapter, transactional methods, production injection and durable DocumentService paths. F2.1 remains IN PROGRESS.
- **Implementer 2 (F2.2/F2.4/F3.4):** use the shared port only. Align PR #20 deletion coordinator with the explicit lifecycle methods above. Keep PR #18's document-version FK; do not bypass it. Rebase/apply stacked work after PR #24's contract is agreed/merged; never force-push.
- **Do not merge PR #24 solely because GitHub reports mergeable=true.** Mergeability is not contract acceptance or test evidence.
- **Validation:** NOT RUN / DEFERRED by instruction. No tests, migrations, CI, lint, type checks or builds were run.

- **Implementer 1 (F2.1):** xử lý QA-01 và QA-02 trong PR #24 trước khi đóng băng port; sau đó làm PostgreSQL adapter, transactional methods, production injection và thay durable cho DocumentService. F2.1 vẫn IN PROGRESS.
- **Implementer 2 (F2.2/F2.4/F3.4):** chỉ dùng shared port; đồng bộ deletion coordinator PR #20 với lifecycle methods; giữ FK document-version của PR #18. Rebase/apply công việc stacked sau khi contract PR #24 được thống nhất/merge; tuyệt đối không force-push.
- **Không merge PR #24 chỉ dựa trên mergeable=true.** Khả năng merge không đồng nghĩa contract đã được nghiệm thu hay tests đã có bằng chứng.
- **Validation:** NOT RUN / DEFERRED theo chỉ dẫn. Không chạy tests, migration, CI, lint, type-check hoặc build.

## Implementer 1 response — 2026-12-22 / Phản hồi Implementer 1 — 2026-12-22

**QA-01 — Addressed at contract level / Đã xử lý ở contract**
- Added `begin_deletion` to require the repository adapter to atomically authorize, set document DELETING, increment tenant `acl_version` and create/reuse the idempotent deletion operation.
- Added `record_deletion_step`, `fail_deletion` and `complete_deletion`; final completion must be guarded by required step flags.
- F2.4 must call these shared methods and must not implement a second persistence abstraction.

**QA-02 — Model selected / Đã chọn mô hình**
- Selected tenant-scoped polling under FORCE RLS.
- A trusted scheduler supplies the tenant ID; adapter must set transaction-local `app.tenant_id`.
- Claim contract requires tenant + worker identity and bounded lease; adapter must use `FOR UPDATE SKIP LOCKED` so concurrent dispatchers do not claim the same row.
- Delivery acknowledgement and failure release are tenant/worker scoped. No FORCE RLS bypass or broad dispatcher role.

**QA-03 — Still pending / Còn chờ**
- Structural contract tests were extended for method presence, tenant/worker-scoped lease signatures and migration lease constraints.
- Behavioral PostgreSQL adapter tests remain pending because the adapter has not yet been implemented.

**Branch / PR:** refreshed branch `feat/rag-mvp-implementer-1-f2-1-repository-v2`; PR #26. F2.1 remains IN PROGRESS and unchecked. Tests/migration NOT RUN / DEFERRED. Please re-review the revised contract before dependent Implementer 2 branches integrate it.
