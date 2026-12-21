from pathlib import Path

from rag_contracts.ports.document_repository import (
    DeletionProgress,
    DocumentCreate,
    DocumentRepository,
    DocumentSnapshot,
    OutboxRecord,
)


def test_document_repository_contract_exports_durable_domain_records():
    assert DocumentCreate.__dataclass_params__.frozen
    assert DocumentSnapshot.__dataclass_params__.frozen
    assert OutboxRecord.__dataclass_params__.frozen
    assert DeletionProgress.__dataclass_params__.frozen
    assert DocumentRepository.__dict__["create_document"]


def test_document_repository_migration_adds_acl_revision_outbox_and_deletion_state():
    migration = Path(
        "packages/rag-contracts/migrations/003_document_repository_outbox.sql"
    ).read_text()

    assert "acl_revision bigint NOT NULL DEFAULT 0" in migration
    assert "CREATE TABLE IF NOT EXISTS document_outbox" in migration
    assert "CREATE TABLE IF NOT EXISTS document_deletion_operations" in migration
    assert "document_outbox_tenant_isolation" in migration
    assert "document_deletion_tenant_isolation" in migration
    assert "UNIQUE (tenant_id, idempotency_key)" in migration
