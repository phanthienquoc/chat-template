import json

import base64
import hashlib

import pytest

from rag_contracts.events import IngestJob, SourceType
from rag_clients.object_store.s3 import S3ObjectStore
from rag_clients.queue.sqs import SqsJobQueue
from rag_clients.cache.redis import RedisCache


class StubS3:
    def generate_presigned_url(self, operation, *, Params, ExpiresIn):
        assert operation == "put_object"
        assert Params["Bucket"] == "rag-test"
        return "https://s3.example/upload"

    def head_object(self, *, Bucket, Key, ChecksumMode):
        content = b"contents"
        return {
            "ContentLength": len(content),
            "ChecksumSHA256": base64.b64encode(hashlib.sha256(content).digest()).decode(),
        }

    def get_object(self, *, Bucket, Key):
        class Body:
            def read(self):
                return b"contents"
        return {"Body": Body()}

    def delete_object(self, *, Bucket, Key):
        return {}


class StubSqs:
    def __init__(self):
        self.messages = []

    def send_message(self, **kwargs):
        self.messages.append(kwargs)
        return {}

    def receive_message(self, **kwargs):
        return {
            "Messages": [{
                "Body": self.messages[0]["MessageBody"],
                "ReceiptHandle": "receipt-1",
            }]
        }

    def delete_message(self, **kwargs):
        self.deleted = kwargs
        return {}


class StubRedis:
    def __init__(self):
        self.values = {}

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, *, ex):
        self.values[key] = value

    async def delete(self, key):
        self.values.pop(key, None)

    async def aclose(self):
        return None


def job():
    return IngestJob(
        event_id="evt-1", idempotency_key="t1:d1:hash:v1",
        tenant_id="t1", doc_id="d1", source_type=SourceType.PDF,
        s3_uri="s3://rag-test/t1/d1/a.pdf", schema_version="v1", acl_version=1,
    )


@pytest.mark.asyncio
async def test_s3_adapter_creates_url_reads_and_deletes():
    store = S3ObjectStore(client=StubS3(), bucket="rag-test")
    url = await store.create_upload_url("t1/d1/a.pdf", content_type="application/pdf", content_length=1024, checksum_sha256="a" * 64)
    assert url.startswith("https://")
    info = await store.head("t1/d1/a.pdf")
    assert info.size_bytes == 8
    assert info.checksum_sha256 == hashlib.sha256(b"contents").hexdigest()
    assert await store.get("t1/d1/a.pdf") == b"contents"
    await store.delete("t1/d1/a.pdf")


@pytest.mark.asyncio
async def test_s3_adapter_rejects_traversal_keys():
    store = S3ObjectStore(client=StubS3(), bucket="rag-test")
    with pytest.raises(ValueError):
        await store.get("../secret")


@pytest.mark.asyncio
async def test_sqs_round_trip_and_acknowledgement():
    client = StubSqs()
    queue = SqsJobQueue(client=client, queue_url="https://sqs.example/queue")
    await queue.publish(job())
    received = await queue.receive()
    assert received == [job()]
    await queue.acknowledge("evt-1")
    assert client.deleted["ReceiptHandle"] == "receipt-1"


@pytest.mark.asyncio
async def test_redis_cache_round_trip():
    client = StubRedis()
    cache = RedisCache(client=client)
    await cache.set("key", b"value", ttl_seconds=10)
    assert await cache.get("key") == b"value"
    await cache.delete("key")
    assert await cache.get("key") is None
