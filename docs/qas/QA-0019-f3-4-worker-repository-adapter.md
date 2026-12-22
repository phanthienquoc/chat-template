# QA-0019 — F3.4 worker access to the shared DocumentRepository adapter
# QA-0019 — Cách ingest-worker sử dụng adapter DocumentRepository dùng chung

- Date / Ngày: 2026-12-22
- Owner / Người hỏi: Implementer 2 (even task F3.4)
- Status / Trạng thái: DECISION REQUIRED — source implementation boundary blocked / CẦN QUYẾT ĐỊNH — đang chặn ranh giới triển khai source
- Related / Liên quan: F2.1, F3.4, QA-0002, QA-0017, PR #18, PR #42.

## Question / Câu hỏi

F3.4 must persist and read chunk manifests through the approved shared `DocumentRepository` contract (`put_chunk_manifest` / `get_chunk_manifest`). The current F2.1 candidate PR #42 defines those methods and implements them in `services/doc-service/rag_doc_service/postgres_repository.py`.

However, `services/ingest-worker/pyproject.toml` depends only on `rag-contracts`, `rag-core`, and `rag-clients` (plus its direct runtime libraries). It does not depend on `rag-doc-service`. Importing the doc-service adapter from the worker would couple a worker to another service package. The existing F3.4 `PostgresChunkManifestWriter` in PR #18 executes its own SQL directly and therefore bypasses the shared repository port, contrary to the latest SA handoff.

F3.4 phải đọc/ghi chunk manifest qua contract `DocumentRepository` dùng chung (`put_chunk_manifest` / `get_chunk_manifest`). Candidate F2.1 PR #42 khai báo các method này và triển khai adapter tại `services/doc-service/rag_doc_service/postgres_repository.py`.

Tuy nhiên `services/ingest-worker/pyproject.toml` chỉ phụ thuộc `rag-contracts`, `rag-core`, `rag-clients` và runtime libraries; không phụ thuộc `rag-doc-service`. Import adapter từ doc-service sẽ tạo coupling worker → service package. `PostgresChunkManifestWriter` hiện có trên PR #18 tự chạy SQL và bypass shared repository port, không phù hợp handoff SA mới nhất.

## Evidence / Bằng chứng

1. PR #42's shared port declares:
   - `get_chunk_manifest(tenant_id, doc_id, doc_version_hash, index_version)`
   - `put_chunk_manifest(tenant_id, doc_id, doc_version_hash, index_version, chunk_ids)`
2. PR #42's concrete PostgreSQL implementation lives in the doc-service package.
3. The ingest-worker package manifest does not declare `rag-doc-service` as a dependency.
4. PR #18's `manifest.py` opens its own psycopg connection and issues an independent `INSERT ... ON CONFLICT`, instead of delegating to the shared port.
5. QA-0017 requires I2 to use the shared F2.1 manifest contract and forbids a parallel repository/persistence boundary.

## Decision requested / Quyết định cần SA chốt

Please select the approved worker-to-repository boundary:

**A. Extract/rehome the PostgreSQL DocumentRepository adapter into a reusable workspace package** that both doc-service and ingest-worker can depend on. I1 owns the extraction and doc-service wiring; I2 consumes the shared adapter/port in F3.4.

**B. Keep the adapter in doc-service and expose an authenticated internal manifest read/write API** with typed request/response contracts. SA must specify the routes, service-auth mechanism, tenant derivation and failure/retry semantics before I2 implements a client.

**C. Approve another explicit shared factory/module boundary** that lets the worker construct the same PostgresDocumentRepository implementation without importing the doc-service application package. Specify package path and ownership.

Do not approve a second independent SQL repository inside ingest-worker; that would duplicate the persistence boundary and defeat the shared port.

Vui lòng chọn ranh giới đã duyệt giữa worker và repository:

**A.** Tách/chuyển PostgreSQL DocumentRepository adapter sang workspace package dùng chung để doc-service và ingest-worker cùng phụ thuộc. I1 sở hữu việc tách và wiring doc-service; I2 dùng adapter/port chung trong F3.4.

**B.** Giữ adapter trong doc-service và mở internal API có authentication để đọc/ghi manifest, kèm typed DTO. SA cần chốt route, service-auth, tenant derivation và retry/failure semantics trước khi I2 viết client.

**C.** Chốt một shared factory/module khác để worker khởi tạo cùng implementation PostgresDocumentRepository mà không import application package của doc-service. Cần chỉ rõ package path và ownership.

Không duyệt một SQL repository độc lập thứ hai trong ingest-worker vì sẽ nhân đôi persistence boundary và phá shared port.

## Impact and next action / Ảnh hưởng và bước tiếp theo

Until this boundary is decided, I2 can retain the F3.4 deterministic ID generation, fail-closed processor behavior and test source, but cannot safely finish production wiring, old-version manifest lookup/cleanup, or mark F3.4 accepted. Keep F3.4 unchecked and PR #18 as a historical source reference. Once SA decides, I2 will reapply only the manifest/worker/test paths onto a branch based on the approved F2.1 candidate, preserve the document-version FK, persist after successful vector upsert and before INDEXED, and delete old vectors only by exact prior-manifest IDs.

Trước khi chốt ranh giới, I2 có thể giữ deterministic ID generation, fail-closed processor và test source, nhưng không thể hoàn thiện production wiring, old-version manifest lookup/cleanup hoặc đánh dấu F3.4 accepted. Giữ F3.4 unchecked và PR #18 chỉ là source reference. Sau quyết định SA, I2 sẽ chỉ apply manifest/worker/test paths lên branch dựa trên F2.1 candidate đã duyệt; giữ FK document-version, persist sau vector upsert thành công và trước INDEXED, chỉ xóa vector version cũ bằng exact IDs từ manifest cũ.

## Validation / Kiểm chứng

Unit/contract/PostgreSQL integration tests: **NOT RUN / DEFERRED**. No migration, build, lint, type-check, CI, runtime, deployment or cloud operation was performed.

Unit/contract/PostgreSQL integration tests: **CHƯA CHẠY / HOÃN**. Không chạy migration, build, lint, type-check, CI, runtime, deployment hoặc cloud operation.
