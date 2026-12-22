# ISSUE-0014 — F3.4 cannot enumerate prior document-version manifests / F3.4 chưa thể liệt kê manifest của phiên bản tài liệu trước

- **Status / Trạng thái:** Blocked on shared-port decision / Bị chặn bởi quyết định shared-port
- **Severity / Mức độ:** High / Cao
- **Affected task / Task ảnh hưởng:** F3.4 durable chunk manifest
- **Owner / Người xử lý:** SA to assign shared contract; I2 worker integration
- **Related / Liên quan:** QA-0020, QA-0022, QA-0023, PR #55

## Evidence / Bằng chứng

The PR #55 `DocumentRepository` port provides exact-key `get_chunk_manifest` and `put_chunk_manifest`, but no method to enumerate prior manifests for a tenant/document. `IngestJob` and `DocumentIngestContext` carry only the current version hash. Therefore the worker cannot obtain exact chunk IDs belonging to a previous document version or index version without adding SQL or a second repository, both prohibited by the approved architecture.

PR #55 publishes the single shared adapter as `rag_storage.PostgresDocumentRepository.from_dsn(dsn)`; I2 must consume it and must not edit I1-owned adapter/protocol files.

## Current safe behavior / Hành vi an toàn hiện tại

- Upsert deterministic vector IDs.
- Read the prior manifest for the exact current document-version/index key.
- Delete only stale IDs from that persisted manifest.
- Persist the new manifest before transitioning to INDEXED.
- Acknowledge SQS only after manifest persistence and successful INDEXED transition.
- Keep failed messages unacknowledged; reject DELETING/DELETED documents.

This covers same-key retry/replacement only. It does not yet clean old document-version or old-index manifests.

## Attempted approaches / Cách đã thử

1. Inspected the approved QA-0020 contract and the PR #55 protocol and adapter source.
2. Inspected the current ingest event/context; neither carries a prior-version identifier.
3. Confirmed that direct SQL, importing doc-service application code, or creating another repository would violate QA-0020.

## Impact / Ảnh hưởng

Old vectors from previous document versions or index versions may remain in Pinecone until exact prior manifests can be enumerated. F3.4 is not complete; F2.4 must continue to fail closed if it cannot obtain a complete trusted manifest.

## Next action / Hành động tiếp theo

SA to approve a tenant-scoped `list_chunk_manifests(tenant_id, doc_id)` or equivalent `get_prior_chunk_manifests` method in the shared `DocumentRepository` port, assign its implementation to I1, and decide old-index retention/cleanup policy. I2 will then add worker-side exact-ID cleanup and tests. No broad Pinecone filter deletion is allowed.

Unit/contract/integration tests, migrations, lint, type-check and build remain **NOT RUN / DEFERRED**. No production/cloud operations were performed.