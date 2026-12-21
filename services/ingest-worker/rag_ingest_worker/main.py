"""Configured SQS worker entrypoint."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import boto3
import httpx
import yaml
from botocore.config import Config

from rag_contracts.settings import get_settings
from rag_core.chunking.csv import CsvSchema
from rag_clients.object_store.s3 import S3ObjectStore
from rag_clients.providers.factory import create_provider_bundle
from rag_clients.providers.textract import TextractOcrProvider
from rag_clients.queue.sqs import SqsJobQueue
from rag_clients.vector_store.pinecone import PineconeVectorStore
from rag_ingest_worker.csv_dataset_loader import PostgresCsvDatasetLoader
from rag_ingest_worker.doc_service_client import DocServiceContextResolver
from rag_ingest_worker.processor import RagIngestProcessor
from rag_ingest_worker.worker import IngestWorker


def load_csv_schemas(directory: Path) -> dict[str, CsvSchema]:
    schemas: dict[str, CsvSchema] = {}
    for path in directory.glob("*.yaml"):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        schemas[path.stem.casefold()] = CsvSchema.model_validate(payload)
    return schemas


async def main() -> None:
    settings = get_settings()
    required = {
        "UPLOAD_BUCKET": settings.upload_bucket,
        "INGEST_QUEUE_URL": settings.ingest_queue_url,
        "DATABASE_URL": settings.database_url,
        "PINECONE_API_KEY": settings.pinecone_api_key,
        "PINECONE_INDEX_HOST": settings.pinecone_index_host,
        "INTERNAL_SERVICE_TOKEN": settings.internal_service_token,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing required ingest-worker settings: {', '.join(missing)}")
    if settings.pinecone_api_key is None or settings.internal_service_token is None:
        raise RuntimeError("Pinecone and internal service credentials are required")

    aws = boto3.Session(region_name=settings.aws_region)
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
        if settings.database_url is None:
            raise RuntimeError("DATABASE_URL is required for CSV analytical dataset loading")
        processor = RagIngestProcessor(
            object_store=object_store,
            embeddings=providers.embeddings,
            vector_store=vector_store,
            bucket=settings.upload_bucket or "",
            context_resolver=context_resolver,
            ocr=TextractOcrProvider(client=aws.client("textract")),
            csv_schemas=load_csv_schemas(Path("configs/csv-schemas")),
            csv_dataset_loader=PostgresCsvDatasetLoader(database_url=settings.database_url),
        )
        worker = IngestWorker(queue=queue, processor=processor)
        await worker.run_forever()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
