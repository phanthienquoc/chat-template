-- QA-0034: canonical current-version pointer. Source-only; do not execute here.
ALTER TABLE documents
    ADD COLUMN current_version_hash text;

ALTER TABLE documents
    ADD CONSTRAINT documents_current_version_fk
    FOREIGN KEY (tenant_id, doc_id, current_version_hash)
    REFERENCES document_versions (tenant_id, doc_id, doc_version_hash)
    DEFERRABLE INITIALLY DEFERRED;

-- Only a sole version is unambiguous. Multi-version legacy documents remain NULL
-- until an operator supplies an authoritative mapping from the upstream source.
WITH single_version AS (
    SELECT tenant_id, doc_id, min(doc_version_hash) AS doc_version_hash
    FROM document_versions
    GROUP BY tenant_id, doc_id
    HAVING count(*) = 1
)
UPDATE documents AS d
SET current_version_hash = sv.doc_version_hash
FROM single_version AS sv
WHERE d.tenant_id = sv.tenant_id
  AND d.doc_id = sv.doc_id;
