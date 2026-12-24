"""Configured query-api entrypoint for local/staging environments."""

from __future__ import annotations

import httpx
from fastapi import FastAPI

from rag_clients.cache.quotas import RedisQuotaStore
from rag_clients.cache.redis import RedisCache
from rag_clients.providers.factory import create_provider_bundle
from rag_clients.sql_store.postgres import PostgresSqlStore
from rag_clients.vector_store.pinecone import PineconeVectorStore
from rag_contracts.settings import get_settings
from rag_core.auth.acl_resolver import DocServiceAclResolver
from rag_core.auth.fastapi import tenant_dependency
from rag_core.auth.jwt_verifier import JwtVerifier
from rag_core.observability import inject_trace_headers
from rag_core.quotas import TenantQuotaManager
from rag_core.retrieval.retriever import RagRetriever
from rag_query_api.analytics import CsvAnalyticsHandler, PostgresDatasetResolver
from rag_query_api.app import create_app
from rag_query_api.quota import QuotaAwareLlmProvider, QuotaAwareRagQueryService
from rag_query_api.service import RagQueryService
from rag_query_api.internal_auth import DualCredentialVerifier, dual_credential_dependency
from rag_query_api.doc_service_client import DocServiceClient


def build_app() -> FastAPI:
    settings = get_settings()
    required = {
        "OAUTH_ISSUER": settings.oauth_issuer,
        "OAUTH_JWKS_URL": settings.oauth_jwks_url,
        "MCP_RESOURCE_URL": settings.mcp_resource_url,
        "PINECONE_API_KEY": settings.pinecone_api_key,
        "PINECONE_INDEX_HOST": settings.pinecone_index_host,
        "INTERNAL_SERVICE_TOKEN": settings.internal_service_token,
        "DATABASE_URL": settings.database_url,
        "QUERY_API_AUDIENCE": settings.query_api_audience,
        "SERVICE_TOKEN_ISSUER": settings.service_token_issuer,
        "SERVICE_TOKEN_JWKS_URL": settings.service_token_jwks_url,
        "SERVICE_TOKEN_ACTOR": settings.service_token_actor,
        "DELEGATION_ISSUER": settings.delegation_issuer,
        "DELEGATION_JWKS_URL": settings.delegation_jwks_url,
        "IDENTITY_ASSERTION_AUDIENCE": settings.identity_assertion_audience,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing required query-api settings: {', '.join(missing)}")
    if (
        settings.pinecone_api_key is None
        or settings.internal_service_token is None
        or settings.database_url is None
    ):
        raise RuntimeError("Pinecone, database and internal service credentials are required")

    http_client = httpx.AsyncClient(
        timeout=45.0,
        event_hooks={"request": [inject_trace_headers]},
    )
    providers = create_provider_bundle(settings, http_client=http_client)
    vector_store = PineconeVectorStore(
        api_key=settings.pinecone_api_key.get_secret_value(),
        index_host=settings.pinecone_index_host or "",
        client=http_client,
    )
    acl_cache = RedisCache.from_url(settings.redis_url)
    quota_manager = TenantQuotaManager(
        store=RedisQuotaStore(client=acl_cache.client),
        rpm_limit=settings.tenant_rpm_limit,
        tpm_limit=settings.tenant_tpm_limit,
        ocr_pages_monthly_limit=settings.tenant_ocr_pages_monthly_limit,
    )
    quota_llm = QuotaAwareLlmProvider(
        delegate=providers.llm,
        quota_manager=quota_manager,
    )
    acl_resolver = DocServiceAclResolver(
        base_url=settings.doc_service_url,
        service_token=settings.internal_service_token.get_secret_value(),
        cache=acl_cache,
        http_client=http_client,
        ttl_seconds=settings.acl_cache_ttl_seconds,
    )
    retriever = RagRetriever(
        embeddings=providers.embeddings,
        vector_store=vector_store,
        acl_resolver=acl_resolver,
        reranker=providers.reranker,
        active_index=settings.active_index,
        hybrid_alpha=settings.hybrid_alpha,
    )
    sql_store = PostgresSqlStore(database_url=settings.database_url)
    dataset_resolver = PostgresDatasetResolver(
        database_url=settings.database_url,
        acl_resolver=acl_resolver,
    )
    analytical_handler = CsvAnalyticsHandler(
        llm=quota_llm,
        sql_store=sql_store,
        dataset_resolver=dataset_resolver,
    )
    query_service = RagQueryService(
        retriever=retriever,
        llm=quota_llm,
        active_index=settings.active_index,
        analytical_handler=analytical_handler,
        cache=acl_cache,
        cache_ttl_seconds=settings.query_cache_ttl_seconds,
    )
    query_service = QuotaAwareRagQueryService(
        delegate=query_service,
        quota_manager=quota_manager,
    )
    verifier = JwtVerifier(
        issuer=settings.oauth_issuer or "",
        audience=settings.mcp_resource_url or "",
        jwks_url=settings.oauth_jwks_url or "",
    )
    if settings.identity_assertion_audience != settings.query_api_audience:
        raise RuntimeError("Identity assertion audience must equal QUERY_API_AUDIENCE")

    dual_verifier = DualCredentialVerifier(
        service_issuer=settings.service_token_issuer or "",
        service_audience=settings.query_api_audience or "",
        service_jwks_url=settings.service_token_jwks_url or "",
        service_actor=settings.service_token_actor or "",
        delegation_issuer=settings.delegation_issuer or "",
        delegation_audience=settings.identity_assertion_audience or "",
        delegation_jwks_url=settings.delegation_jwks_url or "",
        allowed_user_scopes=frozenset(settings.identity_assertion_allowed_scopes),
        replay_store=acl_cache.client,
    )
    doc_service_client = DocServiceClient(
        base_url=settings.doc_service_url,
        service_token=settings.internal_service_token.get_secret_value(),
        client=http_client,
    )
    app = create_app(
        query_service,
        tenant_dependency(verifier),
        internal_tenant_provider=dual_credential_dependency(dual_verifier),
        doc_service_client=doc_service_client,
    )
    app.add_event_handler("shutdown", http_client.aclose)
    app.add_event_handler("shutdown", acl_cache.close)
    return app


app = build_app()
