from __future__ import annotations

import importlib
import sys

import pytest

from rag_contracts.settings import get_settings
from rag_doc_service.postgres_repository import PostgresDocumentRepository


def _set_production_like_environment(monkeypatch) -> None:
    values = {
        "APP_ENV": "test",
        "AWS_REGION": "ap-southeast-1",
        "AWS_ACCESS_KEY_ID": "test-access-key",
        "AWS_SECRET_ACCESS_KEY": "test-secret-key",
        "AWS_EC2_METADATA_DISABLED": "true",
        "UPLOAD_BUCKET": "rag-test-uploads",
        "DATABASE_URL": "postgresql://rag:rag@127.0.0.1:5432/rag_test",
        "INGEST_QUEUE_URL": "http://127.0.0.1:4566/000000000000/rag-ingest",
        "OAUTH_ISSUER": "https://issuer.example.test",
        "OAUTH_JWKS_URL": "https://issuer.example.test/.well-known/jwks.json",
        "MCP_RESOURCE_URL": "https://mcp.example.test",
        "INTERNAL_SERVICE_TOKEN": "test-internal-token",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_build_app_injects_postgres_repository_and_requires_database_url(monkeypatch):
    _set_production_like_environment(monkeypatch)
    get_settings.cache_clear()
    sys.modules.pop("rag_doc_service.main", None)

    try:
        main = importlib.import_module("rag_doc_service.main")
        app = main.build_app()

        service = app.state.document_service
        assert isinstance(service.repository, PostgresDocumentRepository)
        assert service.repository.database_url == (
            "postgresql://rag:rag@127.0.0.1:5432/rag_test"
        )

        monkeypatch.setenv("DATABASE_URL", "")
        get_settings.cache_clear()
        with pytest.raises(RuntimeError, match="DATABASE_URL"):
            main.build_app()
    finally:
        get_settings.cache_clear()
        sys.modules.pop("rag_doc_service.main", None)
