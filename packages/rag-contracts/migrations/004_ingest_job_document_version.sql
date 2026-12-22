-- Bind every newly created ingest event to its exact immutable document and index version.
-- Existing rows remain nullable for historical jobs; complete_upload backfills a matching
-- legacy idempotency-key replay before it can be completed.
ALTER TABLE ingest_jobs
    ADD COLUMN IF NOT EXISTS doc_version_hash text,
    ADD COLUMN IF NOT EXISTS index_version text;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ingest_jobs_document_version_fk'
          AND conrelid = 'ingest_jobs'::regclass
    ) THEN
        ALTER TABLE ingest_jobs
            ADD CONSTRAINT ingest_jobs_document_version_fk
            FOREIGN KEY (tenant_id, doc_id, doc_version_hash)
            REFERENCES document_versions (tenant_id, doc_id, doc_version_hash);
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS ingest_jobs_document_version_idx
    ON ingest_jobs (tenant_id, doc_id, doc_version_hash, index_version, event_id);
