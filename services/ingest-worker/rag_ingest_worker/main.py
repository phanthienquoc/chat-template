"""Configured SQS worker entrypoint."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from uuid import uuid4

import boto3
import httpx
import yaml
from botocore.config import Config

from rag_clients.cache.quotas import RedisQuotaStore
from rag_clients.object_store.s3 import S3ObjectStore
from rag_clients.providers.factory import create_provider_bundle
from rag_clients.providers.textract import TextractOcrProvider
from rag_clients.queue.sqs import SqsJobQueue
from rag_clients.vector_store.pinecone import PineconeVectorStore
from rag_core.chunking.csv import CsvSchema
from rag_core.quotas import TenantQuotaManager
from rag_contracts.settings import get_settings
from rag_ingest_worker.acl_metadata_sync import AclMetadataSyncProcessor
from rag_ingest_worker.acl_outbox_consumer import AclOutboxConsumer
from rag_ingest_worker.csv_dataset import CsvDatasetLoader
from rag_ingest_worker.doc_service_client import DocServiceContextResolver
from rag_ingest_worker.quota_processor import QuotaAwareRagIngestProcessor
from rag_ingest_worker.tenant_source import ConfiguredTenantIdSource
from rag_ingest_worker.worker import IngestWorker
from rag_storage import PostgresDocumentRepository

logger = logging.getLogger(__name__)


def load_csv_schemas(directory: Path) -> dict[str, CsvSchema]:
    schemas: dict[str, CsvSchema] = {}
    for path in directory.glob("*.yaml"):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        schemas[path.stem.casefold()] = CsvSchema.model_validate(payload)
    return schemas


async def main() -> None:
    settings = get_settings()
    required = {
        "DATABASE_URL": settings.database_url,
        "UPLOAD_BUCKET": settings.upload_bucket,
        "INGEST_QUEUE_URL": settings.ingest_queue_url,
        "PINECONE_API_KEY": settings.pinecone_api_key,
        "PINECONE_INDEX_HOST": settings.pinecone_index_host,
        "INTERNAL_SERVICE_TOKEN": settings.internal_service_token,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing required ingest-worker settings: {', '.join(missing)}")
    if (
        settings.database_url is None
        or settings.pinecone_api_key is None
        or settings.internal_service_token is None
    ):
        raise RuntimeError("Database, Pinecone and internal service credentials are required")

    aws = boto3.Session(region_name=settings.aws_region)
    quota_store = RedisQuotaStore.from_url(settings.redis_url)
    quota_manager = TenantQuotaManager(
        store=quota_store,
        rpm_limit=settings.tenant_rpm_limit,
        tpm_limit=settings.tenant_tpm_limit,
        ocr_pages_monthly_limit=settings.tenant_ocr_pages_monthly_limit,
    )
    async with httpx.AsyncClient(timeout=45.0) as http_client:
        providers = create_provider_bundle(settings, http_client=http_client)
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
        queue = SqsJobQueue(
            client=aws.client("sqs", endpoint_url=settings.sqs_endpoint_url),
            queue_url=settings.ingest_queue_url or "",
        )
        vector_store = PineconeVectorStore(
            api_key=settings.pinecone_api_key.get_secret_value(),
            index_host=settings.pinecone_index_host or "",
            client=http_client,
        )
        context_resolver = DocServiceContextResolver(
            base_url=settings.doc_service_url,
            service_token=settings.internal_service_token.get_secret_value(),
            client=http_client,
        )
        document_repository = PostgresDocumentRepository.from_dsn(settings.database_url)
        processor = QuotaAwareRagIngestProcessor(
            object_store=object_store,
            embeddings=providers.embeddings,
            vector_store=vector_store,
            bucket=settings.upload_bucket or "",
            context_resolver=context_resolver,
            csv_schemas=load_csv_schemas(Path("configs/csv-schemas")),
            csv_dataset_loader=CsvDatasetLoader(database_url=settings.database_url),
            ocr=TextractOcrProvider(client=aws.client("textract")),
            quota_manager=quota_manager,
        )
        worker = IngestWorker(
            queue=queue, processor=processor, repository=document_repository
        )

        # ACL polling has an independent lifecycle from the ingest SQS loop.
        # The allowlist is a process-start snapshot supplied by deployment config.
        try:
            tenant_source = ConfiguredTenantIdSource(settings.acl_sync_tenant_ids)
        except ValueError as exc:
            logger.error(
                "ACL metadata poller disabled by invalid ACL_SYNC_TENANT_IDS: %s",
                exc,
            )
            tenant_source = None

        tasks = [asyncio.create_task(worker.run_forever(), name="ingest-sqs-worker")]
        if tenant_source is not None:
            acl_processor = AclMetadataSyncProcessor(
                repository=document_repository, vector_store=vector_store
            )
            acl_consumer = AclOutboxConsumer(
                repository=document_repository,
                processor=acl_processor,
                worker_id=f"acl-sync-{uuid4().hex}",
            )
            tasks.append(
                asyncio.create_task(
                    acl_consumer.run_forever(tenant_source),
                    name="acl-outbox-consumer",
                )
            )
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await quota_store.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
