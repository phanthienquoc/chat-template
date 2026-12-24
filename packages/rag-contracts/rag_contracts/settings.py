"""Environment configuration with validation at the process boundary."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["local", "test", "stg", "prod"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    llm_provider: Literal["bedrock", "anthropic", "openai"] = "bedrock"
    llm_model_id: str = "anthropic.claude-3-5-sonnet"
    embedding_provider: Literal["bedrock", "pinecone", "openai"] = "bedrock"
    embedding_model_id: str = "amazon.titan-embed-text-v2:0"
    embedding_dimension: int = Field(default=1024, ge=1, le=8192)
    rerank_provider: Literal["bedrock", "pinecone", "cohere"] = "bedrock"
    rerank_model_id: str = "cohere.rerank-v3-5:0"
    ocr_provider: Literal["textract"] = "textract"
    pinecone_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    cohere_api_key: SecretStr | None = None
    database_url: str | None = None
    aws_region: str = "ap-southeast-1"
    upload_bucket: str | None = None
    ingest_queue_url: str | None = None
    s3_endpoint_url: str | None = None
    sqs_endpoint_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"
    doc_service_url: str = "http://localhost:8001"
    internal_service_token: SecretStr | None = None
    pinecone_index_host: str | None = None
    oauth_issuer: str | None = None
    oauth_jwks_url: str | None = None
    query_api_audience: str | None = None
    # Separate resource-capable OIDC machine-token issuer (QA-0021).
    service_token_issuer: str | None = None
    service_token_jwks_url: str | None = None
    service_token_actor: str | None = None
    # Dedicated MCP delegation assertion trust (QA-0012); never reuse OAuth JWKS.
    delegation_issuer: str | None = None
    delegation_jwks_url: str | None = None
    identity_assertion_audience: str | None = None
    identity_assertion_allowed_scopes: list[str] = Field(
        default_factory=lambda: ["rag:read", "rag:query"]
    )
    mcp_resource_url: str | None = None
    acl_cache_ttl_seconds: int = Field(default=30, ge=1, le=30)
    query_cache_ttl_seconds: int = Field(default=300, ge=0, le=3600)
    tenant_rpm_limit: int = Field(default=60, ge=1, le=10000)
    tenant_tpm_limit: int = Field(default=60000, ge=1, le=10000000)
    tenant_ocr_pages_monthly_limit: int = Field(default=5000, ge=1, le=1000000)
    active_index_ttl_seconds: int = Field(default=10, ge=1, le=60)
    active_index: str = "v1"
    # Operator-managed tenant allowlist for the ACL metadata sync worker.
    # Empty by default: consumers must fail closed and snapshot this at startup.
    acl_sync_tenant_ids: list[str] = Field(default_factory=list)
    otel_exporter_otlp_endpoint: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
