import pytest

from rag_clients.sql_store.postgres import PostgresSqlStore


def test_postgres_sql_store_requires_database_url():
    with pytest.raises(ValueError, match="database_url"):
        PostgresSqlStore(database_url="")


@pytest.mark.parametrize("timeout", [0, 99, 30001])
def test_postgres_sql_store_rejects_unsafe_timeout(timeout):
    with pytest.raises(ValueError, match="statement_timeout"):
        PostgresSqlStore(database_url="postgresql://localhost/rag", statement_timeout_ms=timeout)


@pytest.mark.parametrize("role", ["rag-readonly", "rag readonly", "RAG_READONLY"])
def test_postgres_sql_store_rejects_unsafe_role_name(role):
    with pytest.raises(ValueError, match="readonly_role"):
        PostgresSqlStore(database_url="postgresql://localhost/rag", readonly_role=role)
