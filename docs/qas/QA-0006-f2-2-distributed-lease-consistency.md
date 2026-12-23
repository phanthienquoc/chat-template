# QA-0006 — F2.2 distributed lease and external vector-store consistency boundary
# QA-0006 — Ranh giới nhất quán lease phân tán F2.2 và vector store bên ngoài

- **Status / Trạng thái:** DECISION RECORDED — implementation may proceed with compensating reconciliation; rollout remains gated on F2.1 adapter and F3.4 manifest / ĐÃ GHI QUYẾT ĐỊNH — được tiếp tục triển khai với cơ chế reconcile bù; rollout vẫn phụ thuộc adapter F2.1 và manifest F3.4.
- **Date / Ngày:** 2026-12-22
- **Source:** PR #27 HEAD `a712905c31d699bbc295a0373c6b09aace52f8ab`; master inspected `17a943aa2815e8f7ef087b0b8dc23dac74f418d6`.
- **Related:** F2.1, F2.2, F3.4; ISSUE-0002, ISSUE-0006, ISSUE-0011; QA-0001 and QA-0005; ADR-0001.

## Decision / Quyết định

The PostgreSQL tenant/document lease with owner identity and monotonically increasing fencing token is the approved cooperative worker-serialization mechanism. It prevents a healthy worker from continuing once it observes lease loss, and gives the consumer a durable ordering epoch. It does **not** provide atomic fencing of Pinecone writes: Pinecone metadata update requests do not carry a repository fencing-token compare-and-set precondition, and an already-issued request may complete after lease expiry or reassignment.

Lease PostgreSQL theo tenant/document, owner và fencing token tăng đơn điệu là cơ chế đã duyệt để tuần tự hóa worker hợp tác. Cơ chế này không fence nguyên tử lệnh ghi Pinecone: API update metadata không có precondition compare-and-set theo token của repository; request đã gửi có thể hoàn tất sau khi lease hết hạn hoặc được cấp lại.

## Required consumer algorithm / Thuật toán consumer bắt buộc

1. Claim the outbox item under tenant RLS and acquire the document lease. Retain the returned owner + fencing token.
2. Before each bounded batch (max 100 IDs; concurrency max 4 per QA-0001), validate lease owner/token/expiry and load the latest authoritative ACL snapshot + `acl_revision`.
3. Patch only the exact persisted manifest IDs using that snapshot.
4. After each batch, re-read lease and ACL revision. If lease ownership/fence changed or revision advanced, stop issuing further batches; do not acknowledge the old event. Release when still owner, otherwise let the lease expire. Enqueue/retry reconciliation from the latest database ACL state.
5. Acknowledge the outbox item only after all manifest IDs have been processed and the post-batch revision remains the one synchronized. Duplicate/stale events are wake-up hints; never treat their payload ACL snapshot as authoritative.
6. Retrieval's authoritative doc-service ACL post-check remains mandatory. It is the security boundary for revocations during the external metadata convergence window. Grants may be temporarily unavailable until metadata catches up.

1. Claim outbox trong tenant RLS và acquire lease document; giữ owner + fencing token.
2. Trước mỗi batch giới hạn (tối đa 100 ID; concurrency tối đa 4 theo QA-0001), validate lease owner/token/expiry và đọc ACL snapshot + `acl_revision` mới nhất.
3. Chỉ patch đúng manifest ID đã persist.
4. Sau mỗi batch, đọc lại lease và ACL revision. Nếu owner/fence đổi hoặc revision tăng, dừng batch tiếp theo; không ack event cũ. Nếu còn owner thì release, nếu không thì để lease hết hạn. Enqueue/retry reconcile từ ACL DB mới nhất.
5. Chỉ ack outbox sau khi xử lý đủ manifest ID và revision sau batch vẫn đúng revision đã đồng bộ. Event trùng/cũ chỉ là wake-up hint; payload ACL không phải nguồn chuẩn.
6. Authoritative ACL post-check của retrieval luôn bắt buộc. Đây là ranh giới bảo mật cho khoảng hội tụ metadata ngoài hệ thống. Grant có thể tạm thời chưa truy xuất được cho tới khi metadata đồng bộ.

## Acceptance / Điều kiện nghiệm thu

- Lease acquisition increments fencing token on new ownership; same-owner renewal retains token; expired/reassigned owner cannot validate, renew, release or ack another owner's work.
- Consumer validates before every batch and checks revision/ownership after every batch; stale event never becomes authoritative.
- A stale/in-flight Pinecone request is handled by a subsequent latest-state reconciliation; documentation and metrics must not claim Pinecone CAS or zero stale-write window.
- Revocation remains fail-closed through authoritative post-check even when metadata is stale.
- F2.2 stays unchecked until durable ACL mutation + outbox transaction, live dispatcher/consumer, F3.4 manifest integration and behavioral coverage are present.
- Tests and all validation remain NOT RUN / DEFERRED unless explicitly authorized later.

- Lease mới phải tăng fencing token; renewal cùng owner giữ token; owner hết hạn/bị thay thế không được validate, renew, release hay ack công việc của owner khác.
- Consumer validate trước từng batch và kiểm tra revision/ownership sau từng batch; event cũ không được coi là nguồn chuẩn.
- Request Pinecone cũ đang chạy phải được khắc phục bằng lần reconcile theo trạng thái mới nhất; không được mô tả có Pinecone CAS hoặc không có cửa sổ stale-write.
- Revocation vẫn fail-closed nhờ authoritative post-check dù metadata còn cũ.
- F2.2 chưa tick hoàn thành cho tới khi có transaction ACL+outbox bền vững, dispatcher/consumer thật, manifest F3.4 tích hợp và behavioral coverage.
- Tests/validation vẫn NOT RUN / DEFERRED nếu chưa được cho phép.

## Handoff / Bàn giao

- **Implementer 1 (odd):** implement the PR #27 repository lease methods transactionally with RLS context and production adapter injection; no new architecture abstraction is needed. Finish the broader F2.1 durable repository and document/version/job/outbox persistence.
- **Implementer 2 (even):** refresh PR #25 from its superseded PR #24 base onto PR #27; implement the consumer algorithm above. Refresh PR #23 to use PR #27's `DeletionContext` and `delete_csv_dataset_atomic`; remove duplicate repository port. F3.4 retains its FK to durable document version.
- **Operator:** task 0.3 remains the only external decision blocking Cognito-specific RFC 8707 selection; use the documented Keycloak fallback only if Cognito fails the spike. This does not block independent F2/F4/F5/F8/F9/F10/F11 tasks.

- **Implementer 1 (task lẻ):** triển khai các method lease của PR #27 bằng transaction có RLS và inject adapter production; không cần thêm abstraction kiến trúc. Hoàn thiện persistence document/version/job/outbox của F2.1.
- **Implementer 2 (task chẵn):** refresh PR #25 từ base PR #24 đã superseded lên PR #27; triển khai thuật toán consumer trên. Refresh PR #23 dùng `DeletionContext` và `delete_csv_dataset_atomic`, bỏ repository riêng. F3.4 giữ FK document-version.
- **Operator:** task 0.3 là quyết định ngoài duy nhất đang chặn lựa chọn RFC 8707 riêng cho Cognito; dùng Keycloak fallback đã ghi nếu spike Cognito thất bại. Không để việc này chặn task độc lập.
