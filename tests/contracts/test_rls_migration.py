from pathlib import Path


def test_initial_schema_enables_rls_for_all_tenant_tables():
    migration = Path("packages/rag-contracts/migrations/001_initial_schema.sql").read_text()
    for table in (
        "documents", "document_versions", "document_acl",
        "chunk_manifest", "ingest_jobs", "csv_datasets",
    ):
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY" in migration
        assert f"tenant_id = current_setting('app.tenant_id', true)" in migration
