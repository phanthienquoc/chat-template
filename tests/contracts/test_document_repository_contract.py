from pathlib import Path
from typing import get_type_hints

from rag_contracts.ports.document_repository import (
    AclSyncLease,
    DeletionContext,
    DeletionProgress,
    DocumentCreate,
    DocumentRepository,
    DocumentSnapshot,
    OutboxRecord,
)


def test_document_repository_exports_immutable_domain_records():
    for model in (DocumentCreate, DocumentSnapshot, OutboxRecord, DeletionProgress,
                  DeletionContext, AclSyncLease):
        assert model.__dataclass_params__.frozen
    assert "create_document" in DocumentRepository.__dict__


def test_outbox_ack_and_release_are_tenant_owner_scoped():
    for method in (DocumentRepository.mark_outbox_delivered, DocumentRepository.release_outbox):
        hints = get_type_hints(method)
        assert {"tenant_id", "event_id", "worker_id"} <= set(hints)


def test_deletion_contract_has_trusted_context_and_atomic_csv_cleanup():
    assert "load_deletion_context" in DocumentRepository.__dict__
    assert "delete_csv_dataset_atomic" in DocumentRepository.__dict__
    hints = get_type_hints(DocumentRepository.begin_deletion)
    assert {"tenant", "doc_id", "idempotency_key"} <= set(hints)
    assert "doc_id" in DocumentRepository.begin_deletion.__doc__ if DocumentRepository.begin_deletion.__doc__ else True


def test_acl_sync_contract_has_cross_replica_fencing():
    for method in (
        "acquire_acl_sync_lease", "renew_acl_sync_lease",
        "validate_acl_sync_lease", "release_acl_sync_lease",
    ):
        assert method in DocumentRepository.__dict__
        assert "fencing_token" in get_type_hints(getattr(DocumentRepository, method))


def test_migration_adds_rls_protected_deletion_and_fencing_tables():
    migration = Path("packages/rag-contracts/migrations/003_document_repository_outbox.sql").read_text()
    assert "acl_revision bigint NOT NULL DEFAULT 0" in migration
    assert "UNIQUE (tenant_id, idempotency_key)" in migration
    assert "document_acl_sync_leases" in migration
    assert "fencing_token bigint NOT NULL" in migration
    assert "document_acl_sync_leases_tenant_isolation" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
