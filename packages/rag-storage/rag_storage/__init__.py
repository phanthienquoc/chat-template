"""Shared durable storage adapters for RAG services and workers."""

from rag_storage.postgres_repository import PostgresDocumentRepository

__all__ = ["PostgresDocumentRepository"]
