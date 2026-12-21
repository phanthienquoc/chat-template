"""Amazon SQS adapter for validated ingestion events."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from rag_contracts.events import IngestJob
from rag_contracts.ports.errors import ProviderUnavailable


class SqsJobQueue:
    def __init__(
        self,
        *,
        client: Any,
        queue_url: str,
        wait_time_seconds: int = 10,
        visibility_timeout: int = 60,
    ) -> None:
        if not queue_url:
            raise ValueError("SQS queue URL is required")
        if not 0 <= wait_time_seconds <= 20:
            raise ValueError("wait_time_seconds must be between 0 and 20")
        if not 1 <= visibility_timeout <= 43200:
            raise ValueError("visibility_timeout must be between 1 and 43200")
        self.client = client
        self.queue_url = queue_url
        self.wait_time_seconds = wait_time_seconds
        self.visibility_timeout = visibility_timeout
        self._receipts: dict[str, str] = {}

    async def publish(self, job: IngestJob) -> None:
        try:
            await asyncio.to_thread(
                self.client.send_message,
                QueueUrl=self.queue_url,
                MessageBody=job.model_dump_json(),
                MessageAttributes={
                    "event_type": {
                        "DataType": "String",
                        "StringValue": "IngestJob",
                    }
                },
            )
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("SQS could not publish ingestion event") from exc

    async def receive(self, *, max_messages: int = 10) -> list[IngestJob]:
        if not 1 <= max_messages <= 10:
            raise ValueError("max_messages must be between 1 and 10")
        try:
            response = await asyncio.to_thread(
                self.client.receive_message,
                QueueUrl=self.queue_url,
                MaxNumberOfMessages=max_messages,
                WaitTimeSeconds=self.wait_time_seconds,
                VisibilityTimeout=self.visibility_timeout,
                MessageAttributeNames=["All"],
            )
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("SQS could not receive ingestion events") from exc
        jobs: list[IngestJob] = []
        for message in response.get("Messages", []):
            job = IngestJob.model_validate_json(message["Body"])
            self._receipts[job.event_id] = message["ReceiptHandle"]
            jobs.append(job)
        return jobs

    async def acknowledge(self, event_id: str) -> None:
        receipt = self._receipts.get(event_id)
        if receipt is None:
            raise KeyError(f"no receipt handle for event {event_id}")
        try:
            await asyncio.to_thread(
                self.client.delete_message,
                QueueUrl=self.queue_url,
                ReceiptHandle=receipt,
            )
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("SQS could not acknowledge ingestion event") from exc
        self._receipts.pop(event_id, None)
