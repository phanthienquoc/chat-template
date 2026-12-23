import pytest

from rag_core.retrieval.cache_key import build_query_cache_key


def key(principal="user-a", acl_version=1, index="v1"):
    return build_query_cache_key(
        principal_id=principal,
        tenant_id="tenant-a",
        query="monthly revenue",
        filters={"year": 2026},
        acl_version=acl_version,
        active_index=index,
    )


def test_cache_key_is_deterministic_and_hides_principal():
    assert key() == key()
    assert "user-a" not in key()


def test_cache_key_changes_when_acl_or_index_changes():
    assert key() != key(acl_version=2)
    assert key() != key(index="v2")
    assert key() != key(principal="user-b")


def test_cache_key_rejects_negative_acl_version():
    with pytest.raises(ValueError):
        key(acl_version=-1)
