from rag_storage import PostgresDocumentRepository


def test_repository_factory_is_tenant_neutral_and_keeps_dsn():
    repository = PostgresDocumentRepository.from_dsn(
        "postgresql://rag:secret@localhost:5432/rag"
    )

    assert repository.database_url == "postgresql://rag:secret@localhost:5432/rag"
