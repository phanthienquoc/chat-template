-- QA-0030: immutable per-operation deletion snapshot and per-resource retry progress.
CREATE UNIQUE INDEX IF NOT EXISTS document_deletion_operations_tenant_operation_idx
    ON document_deletion_operations (tenant_id, operation_id);
CREATE TABLE IF NOT EXISTS document_deletion_snapshots (
    tenant_id text NOT NULL,
    operation_id text NOT NULL,
    doc_id text NOT NULL,
    snapshot jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, operation_id),
    FOREIGN KEY (tenant_id, operation_id)
        REFERENCES document_deletion_operations(tenant_id, operation_id)
);
CREATE TABLE IF NOT EXISTS document_deletion_resource_progress (
    tenant_id text NOT NULL,
    operation_id text NOT NULL,
    resource_type text NOT NULL CHECK (resource_type IN ('vectors', 'object', 'csv_dataset')),
    resource_key text NOT NULL,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, operation_id, resource_type, resource_key),
    FOREIGN KEY (tenant_id, operation_id)
        REFERENCES document_deletion_operations(tenant_id, operation_id)
);
ALTER TABLE document_deletion_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_deletion_snapshots FORCE ROW LEVEL SECURITY;
ALTER TABLE document_deletion_resource_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_deletion_resource_progress FORCE ROW LEVEL SECURITY;
CREATE POLICY document_deletion_snapshots_tenant_isolation ON document_deletion_snapshots
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY document_deletion_resource_progress_tenant_isolation ON document_deletion_resource_progress
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
GRANT SELECT, INSERT, UPDATE, DELETE ON document_deletion_snapshots,
    document_deletion_resource_progress TO rag;
