# ISSUE-0009 — Bổ sung CSV relational loader và ranh giới bảo mật dataset / Implement CSV relational loader and dataset security boundary

- **Trạng thái / Status:** Đã có implementation; chờ validation / Implementation added; validation pending
- **Mức độ / Severity:** High until database integration evidence is available / Cao cho đến khi có bằng chứng tích hợp PostgreSQL
- **Task ảnh hưởng / Affected task:** F4.3 (Implementer 2)
- **Branch:** `feat/rag-mvp-even-f4-3`

## Implementation đã bổ sung / Implementation added

- Bổ sung PostgreSQL CSV dataset loader bất đồng bộ, chuyên biệt; giữ nguyên read-only query adapter.
  / Added a dedicated asynchronous PostgreSQL CSV dataset loader; the read-only query adapter remains unchanged.
- Validate schema và dữ liệu CSV trước khi mở kết nối database.
  / CSV schema and rows are validated before opening the database connection.
- Tạo bảng dataset, masked view, tenant/dataset RLS policy và cập nhật registry trong cùng một transaction.
  / Dataset table, masked view, tenant/dataset RLS policy and registry update are created in one transaction.
- Tên bảng/view/policy được sinh từ SHA-256 của tenant ID và dataset ID; giá trị SQL dùng bound parameters và identifier dùng `psycopg.sql.Identifier`.
  / Table/view/policy identifiers are generated from SHA-256 of tenant and dataset IDs; SQL values use bound parameters and identifiers use `psycopg.sql.Identifier`.
- PII chỉ được giữ trong base table; view cấp cho role đọc thay PII bằng typed NULL. Role đọc không được SELECT trực tiếp base table.
  / PII is retained only in the base table; the reader-facing view replaces PII with typed NULLs. The read role cannot SELECT the base table directly.
- Dataset replacement dùng transaction-scoped advisory lock; transactional DDL và registry upsert hỗ trợ rollback khi lỗi.
  / Dataset replacement uses a transaction-scoped advisory lock; transactional DDL and registry upsert support rollback on failure.
- Bổ sung migration cấp quyền schema cần thiết và hạ quyền superuser của role `rag` trong local Compose để FORCE RLS có hiệu lực.
  / Added a migration for required schema privileges and demoted the local Compose `rag` role from superuser so FORCE RLS is effective.
- Khắc phục fixture test dùng sai newline và khai báo `psycopg[binary]` trực tiếp trong ingest-worker vì worker import driver này.
  / Fixed test fixtures with incorrect newline escaping and declared `psycopg[binary]` directly in ingest-worker because the worker imports this driver.

## Validation đã thêm / Validation added

- Đã thêm unit, contract và optional disposable-PostgreSQL integration tests cho typed values, identifier injection, duplicate keys, tenant isolation, PII masking, rollback và quyền truy cập base table.
  / Added unit, contract and optional disposable-PostgreSQL integration tests for typed values, identifier injection, duplicate keys, tenant isolation, PII masking, rollback and base-table access control.
- Unit tests: **NOT RUN / DEFERRED** theo yêu cầu của user.
  / Unit tests: **NOT RUN / DEFERRED** per user instruction.
- Static checks, type checks, lint, builds và PostgreSQL integration tests: **NOT RUN**; phiên làm việc này chỉ có GitHub repository operations, không có working tree/command runner.
  / Static checks, type checks, lint, builds and PostgreSQL integration tests: **NOT RUN**; this session has GitHub repository operations but no checked-out working tree or command runner.

## Còn phải xác minh / Remaining verification

Chạy trong môi trường dev có PostgreSQL dùng riêng:
 / Run in a dev environment with a disposable PostgreSQL database:

1. `uv run pytest tests/unit/test_csv_dataset_loader.py tests/unit/test_ingest_processor.py tests/contracts/test_csv_dataset_migration.py`
2. `uv run pytest`
3. `uv run --all-packages ruff check .`
4. `uv run --all-packages mypy packages services jobs`
5. PostgreSQL integration tests cho tenant isolation, PII masking, rollback, duplicate keys và identifier injection.
   / PostgreSQL integration tests for tenant isolation, PII masking, rollback, duplicate keys and identifier injection.

**F4.3 chưa được đánh dấu complete** cho đến khi có bằng chứng validation thực tế.
 / **F4.3 must not be marked complete** until actual validation evidence is available.

## Source hardening — null-like string values / Gia cố source — giá trị chuỗi giống null

- Found that `_coerce_value()` treated `NA`, `N/A`, `null` and `none` as NULL for every column type, including strings. This silently changed legitimate business labels/codes such as country code `NA` or the literal text `N/A`.
- Updated coercion so empty strings remain NULL, null sentinel spellings apply only to typed non-string columns, and non-empty string values are preserved verbatim after trimming.
- Added parameterized unit-test source for string literal preservation and non-string null normalization.
- Tests remain **NOT RUN / DEFERRED**; no PostgreSQL, migration, lint, type-check or build validation was executed.

- Phát hiện `_coerce_value()` biến `NA`, `N/A`, `null`, `none` thành NULL cho mọi loại cột, kể cả string. Điều này làm mất các giá trị business hợp lệ như mã quốc gia `NA` hoặc literal `N/A`.
- Đã sửa: chuỗi rỗng vẫn là NULL; sentinel null chỉ áp dụng cho cột non-string; string không rỗng được giữ nguyên sau trim.
- Bổ sung test source dạng parameterized cho string literal và null normalization ở kiểu non-string.
- Tests vẫn **NOT RUN / DEFERRED**; không chạy PostgreSQL, migration, lint, type-check hoặc build.
