import pytest
from pydantic import ValidationError

from rag_contracts.auth import TenantContext
from rag_contracts.vector_record import VectorMetadata, VectorRecord


def test_tenant_context_requires_explicit_scope():
    context = TenantContext(
        issuer="https://issuer.example", subject="user-1", tenant_id="tenant-1",
        audience="https://mcp.example", scopes=frozenset({"rag:read"}),
    )
    context.require_scope("rag:read")
    with pytest.raises(PermissionError):
        context.require_scope("rag:write")


def test_tenant_context_rejects_empty_tenant():
    with pytest.raises(ValidationError):
        TenantContext(issuer="issuer", subject="user", tenant_id="", audience="mcp")


def test_vector_id_is_stable_and_versioned():
    assert VectorRecord.build_id("doc-1", "abc123", 7, 2) == "doc-1#abc123#p7#c2"


@pytest.mark.parametrize("page,index", [(0, 0), (1, -1)])
def test_vector_id_rejects_invalid_coordinates(page, index):
    with pytest.raises(ValueError):
        VectorRecord.build_id("doc", "hash", page, index)


def test_vector_metadata_requires_tenant_and_acl_fields():
    metadata = VectorMetadata(
        tenant_id="t1", doc_id="d1", doc_version_hash="h1", source_type="pdf",
        index_version="v1", visibility="private", owner_id="u1",
    )
    assert metadata.allowed_groups == ()
    with pytest.raises(ValidationError):
        VectorMetadata(
            tenant_id="", doc_id="d1", doc_version_hash="h1", source_type="pdf",
            index_version="v1", visibility="private", owner_id="u1",
        )


def test_vector_record_rejects_mismatched_sparse_arrays():
    metadata = VectorMetadata(
        tenant_id="t1", doc_id="d1", doc_version_hash="h1", source_type="pdf",
        index_version="v1", visibility="private", owner_id="u1",
    )
    with pytest.raises(ValidationError):
        VectorRecord(
            id="d1#h1#p1#c0", values=(0.1,), sparse_indices=(1, 2),
            sparse_values=(0.5,), metadata=metadata,
        )


def test_vector_record_rejects_non_finite_values():
    metadata = VectorMetadata(
        tenant_id="t1", doc_id="d1", doc_version_hash="h1", source_type="pdf",
        index_version="v1", visibility="private", owner_id="u1",
    )
    with pytest.raises(ValidationError):
        VectorRecord(id="d1#h1#p1#c0", values=(float("nan"),), metadata=metadata)
