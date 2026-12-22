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
