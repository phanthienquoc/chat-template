-- Durable repository additions: per-document ACL revision, outbox and lifecycle state.

ALTER TABLE document_acl
    ADD COLUMN IF NOT EXISTS acl_revision bigint NOT NULL DEFAULT 0
    CHECK (acl_revision >= 0);

CREATE TABLE IF NOT EXISTS document_outbox (
    event_id text PRIMARY KEY,
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    doc_id text NOT NULL,
    event_type text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    delivered_at timestamptz,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    lease_owner text,
    lease_until timestamptz,
    last_error text,
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id),
    CHECK ((lease_owner IS NULL) = (lease_until IS NULL))
);
CREATE INDEX IF NOT EXISTS document_outbox_pending_idx
    ON document_outbox (tenant_id, created_at, event_id) WHERE delivered_at IS NULL;
CREATE INDEX IF NOT EXISTS document_outbox_lease_idx
    ON document_outbox (tenant_id, lease_until) WHERE delivered_at IS NULL;

CREATE TABLE IF NOT EXISTS document_deletion_operations (
    operation_id text PRIMARY KEY,
    tenant_id text NOT NULL,
    doc_id text NOT NULL,
    idempotency_key text NOT NULL,
    state text NOT NULL CHECK (state IN ('DELETING', 'RETRYABLE', 'DELETED')),
    vectors_deleted boolean NOT NULL DEFAULT false,
    csv_dataset_deleted boolean NOT NULL DEFAULT false,
    object_deleted boolean NOT NULL DEFAULT false,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id)
);

-- Durable cross-replica ACL sync lease. Fencing token increases on each new owner.
CREATE TABLE IF NOT EXISTS document_acl_sync_leases (
    tenant_id text NOT NULL,
    doc_id text NOT NULL,
    owner_id text NOT NULL,
    fencing_token bigint NOT NULL CHECK (fencing_token > 0),
    lease_until timestamptz NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, doc_id),
    FOREIGN KEY (tenant_id, doc_id) REFERENCES documents(tenant_id, doc_id)
);

ALTER TABLE document_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_outbox FORCE ROW LEVEL SECURITY;
ALTER TABLE document_deletion_operations ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_deletion_operations FORCE ROW LEVEL SECURITY;
ALTER TABLE document_acl_sync_leases ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_acl_sync_leases FORCE ROW LEVEL SECURITY;

CREATE POLICY document_outbox_tenant_isolation ON document_outbox
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY document_deletion_tenant_isolation ON document_deletion_operations
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY document_acl_sync_leases_tenant_isolation ON document_acl_sync_leases
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

GRANT SELECT, INSERT, UPDATE, DELETE ON document_outbox,
    document_deletion_operations, document_acl_sync_leases TO rag;

-- The doc-service connects with the constrained write-capable application role.
-- FORCE RLS remains enabled; every repository transaction sets app.tenant_id locally.
GRANT SELECT, INSERT, UPDATE, DELETE ON tenants, documents, document_versions,
    document_acl, chunk_manifest, ingest_jobs TO rag;

CREATE TABLE IF NOT EXISTS tenant_principal_groups (
    tenant_id text NOT NULL REFERENCES tenants(tenant_id),
    principal_id text NOT NULL,
    group_name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, principal_id, group_name)
);
ALTER TABLE tenant_principal_groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_principal_groups FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_principal_groups_isolation ON tenant_principal_groups
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_principal_groups TO rag;
