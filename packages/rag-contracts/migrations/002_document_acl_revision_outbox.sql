-- Incremental, idempotent migration for document-scoped ACL revisions and outbox.
ALTER TABLE document_acl
    ADD COLUMN IF NOT EXISTS acl_revision bigint NOT NULL DEFAULT 0
    CHECK (acl_revision >= 0);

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

ALTER TABLE outbox_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE outbox_events FORCE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = current_schema()
          AND tablename = 'outbox_events'
          AND policyname = 'outbox_tenant_isolation'
    ) THEN
        CREATE POLICY outbox_tenant_isolation ON outbox_events
            USING (tenant_id = current_setting('app.tenant_id', true))
            WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
    END IF;
END
$$;

GRANT SELECT ON outbox_events TO rag_readonly;
