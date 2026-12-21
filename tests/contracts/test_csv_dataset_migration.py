from pathlib import Path


def test_csv_dataset_migration_demotes_local_superuser_and_grants_schema_create():
    migration = Path(
        "packages/rag-contracts/migrations/002_csv_dataset_loader_security.sql"
    ).read_text()
    assert "ALTER ROLE rag NOSUPERUSER" in migration
    assert "NOBYPASSRLS" in migration
    assert "GRANT CREATE ON SCHEMA public TO rag" in migration
