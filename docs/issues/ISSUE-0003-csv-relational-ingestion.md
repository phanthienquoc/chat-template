# ISSUE-0003 — CSV relational dataset loading and query wiring incomplete

- **Status:** Open
- **Severity:** High
- **Affected area:** F4 CSV ingest, F6 Text-to-SQL, query-api

## Observation

CSV schema validation, PII-excluding row serialization, vector embedding and citation metadata are implemented. The analytical SQL handler and AST guard are also implemented. However, the ingestion pipeline does not yet load CSV rows into tenant-scoped PostgreSQL dataset tables, register dataset metadata, or provide a durable dataset-access resolver. The query-api entrypoint currently wires semantic RAG only; analytical queries return 501 until a handler is injected.

## Required work

1. Implement safe dataset table creation/loading from validated `CsvSchema` definitions.
2. Add tenant-scoped dataset registry and access metadata.
3. Create masked views and enforce RLS / read-only role permissions.
4. Implement a dataset resolver that returns only datasets accessible to the verified principal.
5. Wire `CsvAnalyticsHandler` into query-api.
6. Add SQL-store integration tests for tenant isolation, PII masking, statement timeout, SQL injection and dataset ACL.

## Guardrails

Never accept physical table names directly from a client. Resolve them server-side from accessible dataset metadata, then enforce the SQL AST allowlist again at the database adapter.

## Current-master reconciliation — 2026-12-22 / Đối chiếu master hiện tại — 2026-12-22

The original observation above is stale. Current master contains the transactional CSV dataset loader, ingest-worker wiring, tenant/dataset RLS and masked views (F4.3), and query-api analytics handler/dataset resolver wiring (F6.3). See ISSUE-0009 for implementation details.

Phần mô tả ban đầu phía trên đã cũ. Master hiện tại đã có CSV dataset loader transactional, wiring ingest-worker, RLS tenant/dataset, masked views (F4.3), cùng analytics handler/dataset resolver trong query-api (F6.3). Xem ISSUE-0009 để biết chi tiết implementation.

- **Status / Trạng thái:** Implementation present; acceptance pending / Đã có implementation; chờ nghiệm thu.
- Remaining gate: run the authored unit/contract tests and disposable PostgreSQL integration tests only when the user-authorized validation phase/environment is available. Do not mark F4.3/F6.3 accepted without evidence.
- The current code path is no longer a blocker for implementers; this issue is retained as a validation record and is superseded for implementation scope by ISSUE-0009.
- No test or CI execution was performed during this architecture review.
