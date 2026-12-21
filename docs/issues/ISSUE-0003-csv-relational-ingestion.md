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
