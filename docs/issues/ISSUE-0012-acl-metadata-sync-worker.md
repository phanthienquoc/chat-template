# ISSUE-0012 — ACL metadata synchronization worker / Worker đồng bộ metadata ACL

- **Status / Trạng thái:** Partial implementation on stacked PR; production wiring blocked / Đã có implementation một phần trên PR xếp lớp; wiring production đang bị chặn.
- **Affected task / Task ảnh hưởng:** F2.2 — Implementer 2.
- **Dependency / Phụ thuộc:** F2.1 durable PostgreSQL repository adapter and transactional outbox from Implementer 1; F3.4 durable manifest persistence.
- **Branch / Nhánh:** `feat/rag-mvp-even-f2-2-acl-sync`.

## Implementation / Triển khai

- Added an idempotent ACL metadata processor that accepts only `document.acl.sync.requested` outbox records.
- It reloads the authoritative document ACL, reads exact chunk IDs from the version/index manifest, updates Pinecone metadata in bounded batches (maximum 100 IDs) and concurrency (maximum 4), and re-reads the ACL revision after patching.
- Missing manifests, duplicate/empty IDs, mismatched tenant identity and malformed events fail closed.
- Added Pinecone single-vector metadata update using the official `/vectors/update` endpoint.
- Added unit test source for tenant binding, manifest exactness, ACL metadata, malformed events, revision races and bounds.

- Bổ sung processor đồng bộ metadata ACL, chỉ nhận outbox event `document.acl.sync.requested`.
- Processor đọc lại ACL authoritative, lấy đúng chunk ID từ manifest theo version/index, cập nhật Pinecone theo batch tối đa 100 ID và concurrency tối đa 4, sau đó đọc lại ACL revision.
- Manifest thiếu, ID trùng/rỗng, tenant không khớp hoặc event sai định dạng đều fail-closed.
- Bổ sung Pinecone metadata update cho từng vector qua endpoint `/vectors/update`.
- Bổ sung unit-test source cho tenant binding, manifest, metadata ACL, event lỗi, revision race và giới hạn batch/concurrency.

## Evidence and remaining work / Bằng chứng và phần còn lại

- F2.1 PR #24 currently provides the shared repository port and migration foundation only. It explicitly does not yet provide the PostgreSQL adapter, atomic ACL transaction implementation or production dependency injection.
- F3.4 manifest persistence remains unmerged. The processor is therefore not wired into the SQS/outbox runtime and cannot be accepted end-to-end.
- The repository connector supports file/branch/PR operations but no checked-out command runner. Unit tests, static checks, type checks, lint and build are **NOT RUN / DEFERRED**.
- Intended tests: `uv run pytest tests/unit/test_acl_metadata_sync.py`; full suite: `uv run pytest`.
- Static validation intended later: `uv run --all-packages ruff check .`; `uv run --all-packages mypy packages services jobs`.
- No workflow, production, cloud, database migration execution, cluster or deployment operation was performed.

- PR #24 của F2.1 hiện chỉ cung cấp shared repository port và migration foundation; chưa có PostgreSQL adapter, transaction ACL nguyên tử hoặc production dependency injection.
- F3.4 manifest persistence chưa được merge. Vì vậy processor chưa được nối vào runtime SQS/outbox và chưa thể nghiệm thu end-to-end.
- Processor tuần tự hoá event trong một worker instance và đọc lại revision sau khi patch. Trước khi bật nhiều consumer đồng thời vẫn cần distributed per-document lease/monotonic guard; repository port hiện tại chưa cung cấp thao tác đó.
- Connector chỉ hỗ trợ thao tác file/branch/PR, không có checkout/command runner. Unit tests, static checks, type checks, lint và build đều **NOT RUN / DEFERRED**.
- Lệnh test dự kiến: `uv run pytest tests/unit/test_acl_metadata_sync.py`; full suite: `uv run pytest`.
- Static validation dự kiến: `uv run --all-packages ruff check .`; `uv run --all-packages mypy packages services jobs`.
- Không sửa workflow, không chạy migration, không thao tác production/cloud/cluster và không deploy.

## Reproduction / Next action

Once F2.1 PostgreSQL adapter and F3.4 manifest persistence are merged, wire the outbox dispatcher/consumer to this processor, mark the outbox record delivered only after a stable revision is confirmed, then add disposable PostgreSQL/Pinecone-contract integration coverage. Keep F2.2 unchecked until those steps and validation are complete.

Sau khi PostgreSQL adapter F2.1 và manifest F3.4 được merge, nối outbox dispatcher/consumer vào processor, chỉ đánh dấu outbox delivered sau khi revision ổn định được xác nhận, sau đó bổ sung integration coverage với PostgreSQL dùng riêng và Pinecone contract. Giữ F2.2 chưa tick cho đến khi hoàn thành và validation thực tế.
