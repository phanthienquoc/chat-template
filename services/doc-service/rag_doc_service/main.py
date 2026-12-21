"""Production entrypoint for doc-service; requires explicit OAuth and infrastructure config."""

from __future__ import annotations

import boto3
from botocore.config import Config
from fastapi import FastAPI

from rag_contracts.settings import get_settings
from rag_core.auth.fastapi import tenant_dependency
from rag_core.auth.jwt_verifier import JwtVerifier
from rag_clients.object_store.s3 import S3ObjectStore
from rag_clients.queue.sqs import SqsJobQueue
from rag_clients.tenant_config.postgres import PostgresTenantConfigStore
from rag_clients.document_repository.postgres import PostgresDocumentRepository
from rag_doc_service.app import create_app
from rag_doc_service.service import DocumentService


def build_app() -> FastAPI:
    settings = get_settings()
    required = {
        "UPLOAD_BUCKET": settings.upload_bucket,
        "INGEST_QUEUE_URL": settings.ingest_queue_url,
        "OAUTH_ISSUER": settings.oauth_issuer,
        "OAUTH_JWKS_URL": settings.oauth_jwks_url,
        "MCP_RESOURCE_URL": settings.mcp_resource_url,
        "DATABASE_URL": settings.database_url,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing required doc-service settings: {', '.join(missing)}")
    if settings.internal_service_token is None or settings.database_url is None:
        raise RuntimeError("INTERNAL_SERVICE_TOKEN is required")

    aws = boto3.Session(region_name=settings.aws_region)
    object_store = S3ObjectStore(
        client=aws.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            config=Config(s3={"addressing_style": "path"})
            if settings.s3_endpoint_url
            else None,
        ),
        bucket=settings.upload_bucket or "",
    )
    job_queue = SqsJobQueue(
        client=aws.client("sqs", endpoint_url=settings.sqs_endpoint_url),
        queue_url=settings.ingest_queue_url or "",
    )
    verifier = JwtVerifier(
        issuer=settings.oauth_issuer or "",
        audience=settings.mcp_resource_url or "",
        jwks_url=settings.oauth_jwks_url or "",
    )
    service = DocumentService(
        object_store=object_store,
        job_queue=job_queue,
        bucket=settings.upload_bucket or "",
        tenant_config=PostgresTenantConfigStore(database_url=settings.database_url),
        repository=PostgresDocumentRepository(database_url=settings.database_url),
    )
    return create_app(
        service,
        tenant_dependency(verifier),
        service_token=settings.internal_service_token.get_secret_value(),
    )


app = build_app()
