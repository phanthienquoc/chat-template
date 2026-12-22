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
    # Downstream MCP-to-query-api service-token issuer; distinct from inbound user OAuth.
    service_token_issuer: str | None = None
    service_token_jwks_url: str | None = None
    service_token_endpoint: str | None = None
    service_token_client_id: str | None = None
    service_token_client_secret: SecretStr | None = None
    service_token_client_auth_method: Literal[
        "client_secret_basic", "client_secret_post"
    ] = "client_secret_basic"
    service_token_scopes: tuple[str, ...] = ("rag:query",)
    service_token_safety_skew_seconds: int = Field(default=30, ge=0, le=300)
    query_api_audience: str | None = None
    query_api_resource_url: str | None = None
    oauth_token_endpoint: str | None = None
    oauth_client_id: str | None = None
    oauth_client_secret: SecretStr | None = None
    oauth_client_auth_method: Literal[
        "client_secret_basic", "client_secret_post"
    ] = "client_secret_basic"
    oauth_client_scopes: tuple[str, ...] = ("rag:query",)
    oauth_scope_provider: Literal["generic", "cognito"] = "generic"
    cognito_resource_server_identifier: str | None = None
    cognito_scope_mappings: tuple[str, ...] = ()
    oauth_token_safety_skew_seconds: int = Field(default=30, ge=0, le=300)
    query_api_service_client_id: str | None = None
    identity_assertion_issuer: str | None = None
    identity_assertion_jwks_url: str | None = None
    identity_assertion_actor: str | None = None
    identity_assertion_signing_kid: str | None = None
    identity_assertion_signing_key_pem: SecretStr | None = None
    identity_assertion_allowed_scopes: tuple[str, ...] = ("rag:read",)
    identity_assertion_lifetime_seconds: int = Field(default=45, ge=1, le=60)
    mcp_resource_url: str | None = None
    acl_cache_ttl_seconds: int = Field(default=30, ge=1, le=30)
    query_cache_ttl_seconds: int = Field(default=300, ge=0, le=3600)
    tenant_rpm_limit: int = Field(default=60, ge=1, le=10000)
    tenant_tpm_limit: int = Field(default=60000, ge=1, le=10000000)
    tenant_ocr_pages_monthly_limit: int = Field(default=5000, ge=1, le=1000000)
    active_index_ttl_seconds: int = Field(default=10, ge=1, le=60)
    active_index: str = "v1"
    otel_exporter_otlp_endpoint: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
