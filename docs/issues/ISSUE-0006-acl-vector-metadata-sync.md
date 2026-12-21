# ISSUE-0006 — Synchronize document ACL changes into vector metadata

- **Status:** Open
- **Severity:** High
- **Affected area:** F1 ACL, F2 document service, F5 retrieval

## Observation

Retrieval uses tenant and ACL metadata pre-filters in Pinecone, followed by an authoritative doc-service per-document access check. The post-check prevents unauthorized chunks from reaching the LLM or client even if Pinecone metadata is stale.

However, when a document is shared with a new user/group, the Pinecone pre-filter may still exclude it until its metadata is synchronized. Revocations remain fail-closed because the authoritative post-check denies access, but grants can be delayed or unavailable until synchronization.

## Required work

1. Persist chunk IDs in the document chunk manifest.
2. Add a vector-store metadata update port and Pinecone implementation.
3. On ACL update, increment tenant `acl_version` and enqueue a metadata-sync job transactionally.
4. Update all chunks for the document from the authoritative ACL record.
5. Make synchronization idempotent and retryable; keep post-check mandatory.
6. Add tests for direct-user/group grants, revocation, stale metadata and retry failure.

## Guardrail

Never remove the authoritative doc-service post-check, even after metadata synchronization is reliable.

## Architecture handoff — 2026-12-22 / Bàn giao kiến trúc — 2026-12-22

See [ADR-0001](../architecture/ADR-0001-unblock-contracts.md), §§2–4.

- **Implementer 2 owns F2.2** and must persist the ACL update plus tenant acl_version increment in one PostgreSQL transaction, then write an ACL-metadata-sync outbox event in that same transaction.
- The worker consumes the event idempotently, reads the authoritative ACL snapshot and exact chunk IDs from the durable manifest, then updates metadata for those IDs only.
- Keep the authoritative doc-service access post-check mandatory. Revocation is fail-closed immediately; grants may remain unavailable until metadata sync completes. Do not weaken pre/post-filter rules to hide this delay.
- F2.2's durable write depends on the F2.1 repository foundation (Implementer 1); Implementer 2 can define the handler/worker against the agreed port but must not duplicate persistence.
- No blocker to independent even tasks; this issue remains open until the outbox and vector metadata update path exist.
