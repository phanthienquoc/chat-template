from pathlib import Path
from typing import get_type_hints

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


def test_outbox_claim_is_tenant_scoped_and_leased():
    hints = get_type_hints(DocumentRepository.claim_outbox)
    assert "tenant_id" in hints
    assert "worker_id" in hints
    assert "lease_seconds" in hints
    assert "tenant_id" in get_type_hints(DocumentRepository.mark_outbox_delivered)
    assert "worker_id" in get_type_hints(DocumentRepository.mark_outbox_delivered)


def test_deletion_contract_exposes_atomic_lifecycle_operations():
    for method in ("begin_deletion", "record_deletion_step", "fail_deletion", "complete_deletion"):
        assert method in DocumentRepository.__dict__
    assert "step" in get_type_hints(DocumentRepository.record_deletion_step)


def test_document_repository_migration_adds_acl_revision_leased_outbox_and_deletion_state():
    migration = Path(
        "packages/rag-contracts/migrations/003_document_repository_outbox.sql"
    ).read_text()

    assert "acl_revision bigint NOT NULL DEFAULT 0" in migration
    assert "CREATE TABLE IF NOT EXISTS document_outbox" in migration
    assert "CREATE TABLE IF NOT EXISTS document_deletion_operations" in migration
    assert "document_outbox_tenant_isolation" in migration
    assert "document_deletion_tenant_isolation" in migration
    assert "lease_owner text" in migration
    assert "lease_until timestamptz" in migration
    assert "CHECK ((lease_owner IS NULL) = (lease_until IS NULL))" in migration
    assert "UNIQUE (tenant_id, idempotency_key)" in migration
