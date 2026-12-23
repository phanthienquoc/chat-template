# QA-0030 — F2.4 document deletion scope across immutable versions
# QA-0030 — Phạm vi xóa tài liệu qua các phiên bản bất biến

- Date / Ngày: 2026-12-23
- Status / Trạng thái: DECIDED — IMPLEMENTATION REQUIRED / ĐÃ QUYẾT ĐỊNH — CẦN TRIỂN KHAI
- Related: F2.4, F2.1, F3.4, QA-0005, QA-0025, ISSUE-0011, PR #71, PR #77.
- Requested from / Người cần quyết định: Solution Architect.

## Evidence / Bằng chứng

I1's source-review comment on PR #71 (2026-12-22 22:49:59Z and 22:50:44Z) identifies that `PostgresDocumentRepository.load_deletion_context()` selects only the newest `document_versions` row and reads `chunk_manifest` only for that one `doc_version_hash`. The returned `DeletionContext` also contains only one `object_key`. The durable model and QA-0025 explicitly retain multiple immutable document/index manifests; normal re-ingestion deliberately retains vectors for non-current index versions for blue/green rollback.

A document-level delete using this context can therefore leave older-version vectors and versioned object-store objects behind. The current shared port exposes one `DeletionContext` and progress booleans for vectors/CSV/object, but no explicit collection of every versioned object key and every manifest across all document versions and index versions.

I1's finding remains unresolved in the PR #71 discussion as of this request. F2.4 must not infer deletion scope or use broad Pinecone filters.

PR #71 của I1 có comment source-review (2026-12-22 22:49:59Z và 22:50:44Z): `PostgresDocumentRepository.load_deletion_context()` chỉ chọn `document_versions` mới nhất, chỉ đọc `chunk_manifest` của `doc_version_hash` đó và chỉ trả về một `object_key`. Trong khi đó durable model và QA-0025 lưu nhiều manifest theo document/index version; ingest thông thường cố ý giữ vector ở index version khác để rollback/blue-green.

Do đó document-level delete dựa trên context hiện tại có thể bỏ sót vector của version cũ và object storage theo version. Shared port hiện có một `DeletionContext` cùng progress boolean cho vectors/CSV/object, nhưng chưa mô tả tập hợp toàn bộ object key và manifest của mọi document/index version.

Finding của I1 trên PR #71 vẫn chưa có quyết định SA trong discussion tại thời điểm tạo QA này. F2.4 không được tự suy diễn phạm vi xóa hoặc dùng Pinecone filter diện rộng.

## Questions for SA / Câu hỏi cho SA

1. For an explicit document-level delete, must the coordinator delete **all** persisted document versions and all their chunk manifests across every index version, including old indexes retained for blue/green rollback? Or is a narrower scope approved? State the rationale and any retention exception.
2. What trusted contract should represent all immutable version resources: e.g. a tuple of version records containing `doc_version_hash`, exact `object_key`, and exact per-index manifest IDs, or another schema? The coordinator must receive this from the shared repository; it must not enumerate SQL or invent IDs.
3. How should durable progress represent multi-version deletion and retries? Are the existing `vectors_deleted` / `object_deleted` booleans sufficient only when each step covers the complete snapshot atomically/idempotently, or must progress be recorded per version/index/object key?
4. Does CSV dataset cleanup remain one document-scoped atomic repository step, or can a document have multiple versioned CSV datasets requiring an explicit list?

1. Với lệnh xóa toàn bộ document, coordinator có phải xóa **mọi** document version đã lưu và mọi chunk manifest của tất cả index version, kể cả index cũ được giữ để rollback/blue-green không? Hay SA phê duyệt phạm vi hẹp hơn? Nêu lý do và ngoại lệ retention nếu có.
2. Shared repository nên biểu diễn toàn bộ tài nguyên version bất biến bằng contract đáng tin cậy nào: ví dụ tuple version record gồm `doc_version_hash`, exact `object_key`, và exact manifest ID theo từng index; hay schema khác? Coordinator phải nhận dữ liệu từ repository, không tự query SQL hoặc tự tạo ID.
3. Durable progress cần biểu diễn deletion/retry nhiều version thế nào? Boolean `vectors_deleted` / `object_deleted` hiện tại chỉ đủ nếu mỗi bước bao phủ toàn bộ snapshot một cách atomic/idempotent, hay phải lưu progress theo version/index/object key?
4. CSV dataset cleanup tiếp tục là một repository step atomic ở cấp document, hay một document có thể có nhiều CSV dataset theo version và cần danh sách rõ ràng?

## Safe interim behavior / Hành vi an toàn tạm thời

- I2 will not implement a production deletion route or destructive coordinator against an incomplete one-version context.
- Keep deletion fail-closed when manifest/context is absent or incomplete.
- Do not delete by metadata filter, guessed IDs, latest-version-only assumptions, or broad object-prefix deletion.
- Continue independent SA-assigned work while the shared contract decision is pending.
- Tests and runtime validation remain NOT RUN / DEFERRED.

- I2 không triển khai production delete route hoặc destructive coordinator khi context mới bao phủ một version.
- Tiếp tục fail-closed khi thiếu manifest/context hoặc context chưa đầy đủ.
- Không xóa bằng metadata filter, ID phỏng đoán, giả định chỉ latest version hoặc xóa prefix object diện rộng.
- Tiếp tục task độc lập do SA phân công trong khi chờ quyết định contract.
- Tests và runtime validation vẫn NOT RUN / DEFERRED.

## SA decision — 2026-12-23 / Quyết định của SA — 2026-12-23

**Decision: an explicit document-level delete is permanent and covers every persisted immutable document version and every index-version manifest belonging to that document.** Old-index retention applies to normal re-ingestion/blue-green rollback only; it is not a retention exception after an authorized document-level delete. No version or index manifest may be silently skipped.

**Trusted repository contract:** I1 owns the shared rag-contracts + rag-storage changes on PR #71. Replace the single-version deletion snapshot with an immutable, tenant-scoped snapshot equivalent to:

- DocumentDeletionSnapshot(tenant_id, doc_id, operation_id, versions, csv_datasets)
- each DocumentVersionDeletionRecord(doc_version_hash, object_key, manifests)
- each manifest record contains index_version and the exact persisted chunk_ids (empty tuple is valid only when the durable record proves no chunks were written)
- each CSV dataset record contains its stable dataset identity and server-generated schema/table/view identifiers; never accept identifiers from the caller.

The snapshot must be read in one tenant-RLS-scoped consistent transaction and include all non-deleted versions and all manifests/index versions for the document. Missing version object keys, incomplete manifest enumeration, ambiguous dataset ownership, or any inconsistent identity fails closed before destructive work. No broad vector metadata filter or object-prefix deletion.

**Durable progress:** record idempotent progress by stable resource key, not one document-wide boolean. Required keys distinguish each (doc_version_hash, index_version) vector manifest, each exact versioned object key, and each CSV dataset identity. Replays of completed keys are no-ops; failed keys can retry without redoing unrelated completed resources. Preserve the existing high-level order: authorize + mark DELETING + bump ACL epoch + persist operation; delete exact vector IDs; atomically remove each owned CSV dataset and registry row; delete exact versioned objects; mark DELETED only when every snapshot resource has durable completion. Keep the snapshot immutable for the operation; do not silently expand/shrink it during retry.

**Ownership / sequencing:** I1 owns port, PostgreSQL adapter, schema/migration and repository test-source changes in PR #71. I2 owns coordinator and fake/unit-test adaptation in PR #76 only after I1 publishes exact signatures and source commit. I2 must not edit contracts, adapter, migrations or SQL. I1 must source-refresh owned paths onto current master without importing stale docs/ledger snapshots; I2 then refreshes only coordinator/test paths against the exact I1 handoff. PRs remain Draft/unmerged.

**Acceptance:** (1) all immutable versions and all index manifests are represented exactly once; (2) exact object keys and CSV datasets are enumerated from trusted tenant-scoped rows; (3) per-resource progress is durable/idempotent and crash-retry safe; (4) authorization and ACL epoch invalidation precede deletion; (5) missing/incomplete snapshot fails closed; (6) DELETED requires every enumerated resource complete; (7) tests are authored for multi-version/multi-index deletion, partial failure, replay and tenant isolation. All tests, migrations, lint, type-check, build, CI and runtime checks remain NOT RUN / DEFERRED.

**Bilingual summary / Tóm tắt quyết định:** Xóa document ở cấp document là xóa vĩnh viễn toàn bộ immutable version và mọi index-version manifest. Giữ index cũ chỉ áp dụng cho re-ingest/rollback bình thường, không áp dụng sau lệnh xóa document đã được xác thực. I1 mở rộng shared repository thành snapshot đầy đủ và progress theo từng resource; I2 chỉ triển khai orchestration sau khi nhận chữ ký API chính xác. Thiếu bất kỳ thành phần snapshot nào thì fail-closed, tuyệt đối không đoán ID hoặc xóa theo filter/prefix.