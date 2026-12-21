CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_readonly') THEN
        CREATE ROLE rag_readonly NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END
$$;

ALTER ROLE rag_readonly SET default_transaction_read_only = on;

CREATE TABLE IF NOT EXISTS tenants (
    tenant_id text PRIMARY KEY,
    acl_version bigint NOT NULL DEFAULT 0 CHECK (acl_version >= 0),
    active_index text NOT NULL DEFAULT 'v1',
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS documents (
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    doc_id text NOT NULL,
    owner_id text NOT NULL,
    filename text NOT NULL,
    source_type text NOT NULL CHECK (source_type IN ('pdf', 'csv')),
    status text NOT NULL DEFAULT 'UPLOADED',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, doc_id)
);

CREATE TABLE IF NOT EXISTS document_versions (
    tenant_id text NOT NULL,
    doc_id text NOT NULL,
    doc_version_hash text NOT NULL,
    object_key text NOT NULL,
    size_bytes bigint NOT NULL CHECK (size_bytes > 0),
    status text NOT NULL DEFAULT 'UPLOADED',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, doc_id, doc_version_hash),
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id)
);

CREATE TABLE IF NOT EXISTS document_acl (
    tenant_id text NOT NULL,
    doc_id text NOT NULL,
    visibility text NOT NULL CHECK (visibility IN ('private', 'group', 'org_public')),
    owner_id text NOT NULL,
    allowed_users text[] NOT NULL DEFAULT '{}',
    allowed_groups text[] NOT NULL DEFAULT '{}',
    classification text NOT NULL DEFAULT 'internal',
    acl_revision bigint NOT NULL DEFAULT 0 CHECK (acl_revision >= 0),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, doc_id),
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id)
);

CREATE TABLE IF NOT EXISTS outbox_events (
    event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    event_type text NOT NULL,
    aggregate_id text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    delivered_at timestamptz,
    delivery_attempts integer NOT NULL DEFAULT 0 CHECK (delivery_attempts >= 0)
);

CREATE INDEX IF NOT EXISTS outbox_events_pending_idx
    ON outbox_events (created_at) WHERE delivered_at IS NULL;

CREATE TABLE IF NOT EXISTS chunk_manifest (
    tenant_id text NOT NULL,
    doc_id text NOT NULL,
    doc_version_hash text NOT NULL,
    index_version text NOT NULL,
    chunk_ids text[] NOT NULL DEFAULT '{}',
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, doc_id, doc_version_hash, index_version),
    FOREIGN KEY (tenant_id, doc_id, doc_version_hash)
        REFERENCES document_versions(tenant_id, doc_id, doc_version_hash)
);

CREATE TABLE IF NOT EXISTS ingest_jobs (
    event_id text PRIMARY KEY,
    idempotency_key text NOT NULL UNIQUE,
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    doc_id text NOT NULL,
    state text NOT NULL,
    attempt integer NOT NULL DEFAULT 1 CHECK (attempt > 0),
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id)
);

CREATE TABLE IF NOT EXISTS csv_datasets (
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    dataset_id text NOT NULL,
    doc_id text NOT NULL,
    owner_id text NOT NULL,
    visibility text NOT NULL CHECK (visibility IN ('private', 'group', 'org_public')),
    allowed_users text[] NOT NULL DEFAULT '{}',
    allowed_groups text[] NOT NULL DEFAULT '{}',
    schema_version text NOT NULL,
    table_name text NOT NULL,
    allowed_columns text[] NOT NULL DEFAULT '{}',
    masked_columns text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, dataset_id),
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id)
);

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
ALTER TABLE document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE document_acl ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_acl FORCE ROW LEVEL SECURITY;
ALTER TABLE outbox_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE outbox_events FORCE ROW LEVEL SECURITY;
ALTER TABLE chunk_manifest ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunk_manifest FORCE ROW LEVEL SECURITY;
ALTER TABLE ingest_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingest_jobs FORCE ROW LEVEL SECURITY;
ALTER TABLE csv_datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE csv_datasets FORCE ROW LEVEL SECURITY;

CREATE POLICY tenants_isolation ON tenants
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY documents_tenant_isolation ON documents
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY versions_tenant_isolation ON document_versions
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY acl_tenant_isolation ON document_acl
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY outbox_tenant_isolation ON outbox_events
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY manifest_tenant_isolation ON chunk_manifest
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY jobs_tenant_isolation ON ingest_jobs
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY datasets_tenant_isolation ON csv_datasets
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

GRANT SELECT ON tenants, documents, document_versions, document_acl,
    outbox_events, chunk_manifest, ingest_jobs, csv_datasets TO rag_readonly;

-- Local Compose uses the "rag" login role. Grant the read-only role explicitly;
-- staging must grant rag_readonly to its configured application login role.
GRANT rag_readonly TO rag;
