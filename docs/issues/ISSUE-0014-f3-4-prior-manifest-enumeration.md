# ISSUE-0014 — Prior chunk manifest enumeration / Liệt kê manifest chunk phiên bản cũ

- Status / Trạng thái: DECIDED — implementation in progress / ĐÃ QUYẾT ĐỊNH — chờ triển khai
- Severity / Mức độ: High / Cao
- Owner / Chủ sở hữu: I1 shared port + adapter; I2 worker consumer
- Related: QA-0023, QA-0025, PR #55, PR #56

## Decision / Quyết định

Implement `ChunkManifestRecord` and tenant-scoped `list_chunk_manifests(tenant_id, doc_id)` in the shared `rag-contracts` port and `rag-storage` adapter. Adapter queries must constrain tenant and document under transaction-local RLS and return exact persisted chunk IDs only.

After the replacement manifest is durable, I2 deletes exact IDs from older document-version manifests for the same index version. Retain non-current index-version manifests/vectors for blue-green rollback; ordinary ingestion must not delete them. No broad vector filter deletion and no duplicate repository/SQL.

## Acceptance / Nghiệm thu

I1 adds typed contract, implementation, exports and tests. I2 consumes the method, deletes only exact IDs, excludes the current key and retries safely. Tests remain NOT RUN / DEFERRED.


## Live implementation status / Trạng thái triển khai thực tế — 2026-12-22

I1 has published the shared source implementation on PR #55, head `04d13c44a33e326ca9fc1010d1da084999626465`: immutable `ChunkManifestRecord`, tenant-scoped `list_chunk_manifests(tenant_id, doc_id)`, package exports, adapter implementation and authored test sources. This closes the I1 API implementation portion at source level; source review remains ongoing and no tests/validation have run.

I2 still owns the worker consumer on PR #56. Its current head remains stacked on an older #55 base and has not yet consumed the newly published enumeration API. Reapply only ingest-worker source/test paths on the exact latest #55 head, then delete exact IDs from older document versions for the same index only. Retain old-index vectors/manifests. Runtime/test validation remains NOT RUN / DEFERRED.
