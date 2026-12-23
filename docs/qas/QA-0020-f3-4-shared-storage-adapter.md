# QA-0020 — Shared PostgreSQL repository adapter for F3.4
# QA-0020 — Adapter PostgreSQL dùng chung cho F3.4

- Date / Ngày: 2026-12-22
- Owner / Người hỏi: Implementer 2 (F3.4)
- Status / Trạng thái: DECIDED — option A / ĐÃ QUYẾT ĐỊNH — phương án A
- Related: QA-0019, QA-0002, QA-0017, F2.1, F3.4, PR #48, PR #51.

## Decision / Quyết định

Choose **Option A**: extract/rehome the concrete PostgreSQL implementation of `DocumentRepository` into a reusable workspace package. The package will be named `rag-storage`, located at `packages/rag-storage`, and expose the existing adapter implementation as a library; it must not contain FastAPI application wiring, service business logic, SQS dispatch, or doc-service-only dependencies.

Chọn **phương án A**: tách/chuyển implementation PostgreSQL của `DocumentRepository` sang workspace package dùng chung. Package tên `rag-storage`, tại `packages/rag-storage`, expose adapter hiện có dưới dạng thư viện; không chứa FastAPI application wiring, business logic của service, SQS dispatch hoặc dependency chỉ thuộc doc-service.

## Ownership and dependency direction / Ownership và chiều phụ thuộc

- I1 owns extraction of the current adapter from `services/doc-service/rag_doc_service/postgres_repository.py` into `packages/rag-storage/rag_storage/postgres_repository.py`, package metadata, root workspace registration, and doc-service dependency/import wiring.
- I2 owns adding `rag-storage` as an ingest-worker workspace dependency and using the shared adapter/factory for manifest persistence. I2 must not copy adapter SQL or create another repository.
- `rag-storage` may depend on `rag-contracts` and psycopg only. It must not depend on `rag-doc-service`, FastAPI, query-api, or ingest-worker.
- Both doc-service and ingest-worker depend inward on `rag-storage`; there is no service-to-service package dependency and no circular dependency.
- The `DocumentRepository` protocol remains in `rag-contracts`; the concrete adapter is constructed by each process from its own database configuration and tenant context.

- I1 sở hữu việc chuyển adapter hiện tại từ `services/doc-service/rag_doc_service/postgres_repository.py` sang `packages/rag-storage/rag_storage/postgres_repository.py`, package metadata, đăng ký workspace root và wiring dependency/import cho doc-service.
- I2 sở hữu việc thêm `rag-storage` vào dependency workspace của ingest-worker và sử dụng adapter/factory dùng chung để persist manifest. I2 không được copy SQL adapter hoặc tạo repository thứ hai.
- `rag-storage` chỉ được phụ thuộc `rag-contracts` và psycopg; không phụ thuộc `rag-doc-service`, FastAPI, query-api hoặc ingest-worker.
- Doc-service và ingest-worker cùng phụ thuộc vào `rag-storage`; không có service-to-service package dependency hoặc circular dependency.
- Protocol `DocumentRepository` vẫn nằm trong `rag-contracts`; mỗi process tự khởi tạo adapter bằng DB config và tenant context của chính nó.

## Factory and transaction contract / Contract factory và transaction

Expose a small typed constructor/factory, e.g. `PostgresDocumentRepository.from_dsn(dsn, ...)` or an equivalent explicit connection-factory injection. Preserve all 28 current protocol methods and their signatures/semantics. Do not create a process-global pool or tenant-bound singleton. Every repository operation must retain transaction-local tenant RLS context; worker calls must supply the verified tenant from the trusted ingest event, never a user-controlled payload field.

Expose constructor/factory typed nhỏ, ví dụ `PostgresDocumentRepository.from_dsn(dsn, ...)` hoặc cơ chế inject connection factory tương đương. Giữ nguyên 28 method hiện tại và semantics/signature. Không tạo pool global gắn tenant hoặc singleton tenant-bound. Mọi repository operation phải giữ transaction-local tenant RLS context; worker lấy tenant từ ingest event đáng tin cậy, không từ field do user kiểm soát.

## F3.4 sequencing / Trình tự F3.4

1. I1 publishes the shared package extraction on its F2.1-owned source branch and updates doc-service to import it.
2. I2 can continue deterministic chunk IDs and manifest DTO/processor/test source immediately, but must not wire production persistence until the package path/API is committed or explicitly handed off.
3. After I1 publishes the package commit, I2 adds only ingest-worker dependency/wiring and calls `put_chunk_manifest` / `get_chunk_manifest` through the shared adapter.
4. Persist the exact manifest after successful vector upsert and before document status becomes INDEXED. Preserve document-version FK and exact old-version manifest IDs for cleanup. Failed persistence must prevent INDEXED and trigger retry-safe compensation/reconciliation.

1. I1 publish package dùng chung trên nhánh source F2.1 và cập nhật doc-service import package đó.
2. I2 tiếp tục deterministic chunk IDs, manifest DTO/processor/test source ngay, nhưng chưa wiring production persistence cho tới khi package path/API được commit hoặc handoff rõ ràng.
3. Sau khi I1 publish commit package, I2 chỉ thêm dependency/wiring cho ingest-worker và gọi `put_chunk_manifest` / `get_chunk_manifest` qua adapter dùng chung.
4. Persist manifest chính xác sau vector upsert thành công và trước khi document status thành INDEXED. Giữ FK document-version và exact manifest IDs của version cũ để cleanup. Nếu persist lỗi thì không được INDEXED và phải retry/compensate an toàn.

## Acceptance / Tiêu chí nghiệm thu

- Exactly one PostgreSQL implementation of the shared port exists in `rag-storage`.
- Doc-service and ingest-worker import the same implementation; neither imports the other's application package.
- All 28 protocol methods remain implemented with matching semantics.
- Tenant-local RLS, transaction boundaries, outbox event filtering, lease/fencing, idempotency and deletion behavior are preserved.
- F3.4 manifest write/read uses shared adapter, deterministic IDs, version FK, fail-closed behavior and exact prior-manifest cleanup.
- Add package/worker unit and contract test source. Runtime tests, migration execution, lint/type/build and integration checks remain NOT RUN / DEFERRED.

- Chỉ tồn tại một PostgreSQL implementation của shared port trong `rag-storage`.
- Doc-service và ingest-worker cùng import implementation; không package nào import application package của package kia.
- Giữ đủ 28 method protocol với semantics tương ứng.
- Bảo toàn tenant-local RLS, transaction, outbox event filter, lease/fencing, idempotency và deletion.
- F3.4 ghi/đọc manifest qua adapter dùng chung, deterministic ID, version FK, fail-closed và cleanup đúng manifest cũ.
- Bổ sung source unit/contract tests cho package và worker. Runtime tests, migration execution, lint/type/build và integration checks vẫn NOT RUN / DEFERRED.

## Guardrails / Giới hạn

No new service API, no second SQL repository, no import from doc-service into ingest-worker, no schema redesign, and no runtime validation prerequisite. Keep all PRs draft/unmerged until source review and later environment-backed validation.
