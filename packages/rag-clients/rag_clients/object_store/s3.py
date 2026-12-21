"""Amazon S3 object storage adapter."""

from __future__ import annotations

import asyncio
import base64
import re
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from rag_contracts.ports.errors import ProviderUnavailable
from rag_contracts.ports.interfaces import ObjectInfo


class S3ObjectStore:
    def __init__(self, *, client: Any, bucket: str) -> None:
        if not bucket:
            raise ValueError("S3 bucket is required")
        self.client = client
        self.bucket = bucket

    @staticmethod
    def _validate_key(key: str) -> None:
        if not key or key.startswith("/") or any(part in {"", ".", ".."} for part in key.split("/")):
            raise ValueError("object key must be a safe relative path")

    async def create_upload_url(
        self, key: str, *, content_type: str, content_length: int,
        checksum_sha256: str, expires_in: int = 900,
    ) -> str:
        self._validate_key(key)
        if content_length < 1:
            raise ValueError("content_length must be positive")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", checksum_sha256):
            raise ValueError("checksum_sha256 must be a SHA-256 hex digest")
        if not 1 <= expires_in <= 3600:
            raise ValueError("upload URL expiry must be between 1 and 3600 seconds")
        try:
            return await asyncio.to_thread(
                self.client.generate_presigned_url,
                "put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                    "ContentType": content_type,
                    "ContentLength": content_length,
                    "ChecksumSHA256": base64.b64encode(
                        bytes.fromhex(checksum_sha256)
                    ).decode("ascii"),
                },
                ExpiresIn=expires_in,
            )
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("S3 could not create an upload URL") from exc

    async def head(self, key: str) -> ObjectInfo:
        self._validate_key(key)
        try:
            response = await asyncio.to_thread(
                self.client.head_object, Bucket=self.bucket, Key=key, ChecksumMode="ENABLED"
            )
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("S3 object metadata could not be read") from exc
        checksum = response.get("ChecksumSHA256")
        checksum_hex = (
            base64.b64decode(checksum, validate=True).hex() if checksum else None
        )
        return ObjectInfo(
            size_bytes=int(response.get("ContentLength", 0)),
            checksum_sha256=checksum_hex,
        )

    async def get(self, key: str) -> bytes:
        self._validate_key(key)
        try:
            response = await asyncio.to_thread(
                self.client.get_object, Bucket=self.bucket, Key=key
            )
            return await asyncio.to_thread(response["Body"].read)
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("S3 object could not be read") from exc

    async def delete(self, key: str) -> None:
        self._validate_key(key)
        try:
            await asyncio.to_thread(
                self.client.delete_object, Bucket=self.bucket, Key=key
            )
        except (ClientError, BotoCoreError) as exc:
            raise ProviderUnavailable("S3 object could not be deleted") from exc
