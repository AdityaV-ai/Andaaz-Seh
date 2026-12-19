"""Blob storage on S3 with presigned PUT URLs (audio never passes through API Gateway)."""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

from andaaz.ports import UploadTarget

UPLOAD_TTL_SECONDS = 10 * 60


class S3BlobStorage:
    def __init__(self, client: Any, bucket: str):
        self._s3 = client
        self._bucket = bucket

    @property
    def bucket(self) -> str:
        return self._bucket

    def upload_target(self, key: str, content_type: str, size_bytes: int) -> UploadTarget:
        url = self._s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": self._bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=UPLOAD_TTL_SECONDS,
            HttpMethod="PUT",
        )
        return UploadTarget(url=url, method="PUT", headers={"Content-Type": content_type}, expires_in=UPLOAD_TTL_SECONDS)

    def exists(self, key: str) -> bool:
        try:
            self._s3.head_object(Bucket=self._bucket, Key=key)
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def size(self, key: str) -> int:
        return int(self._s3.head_object(Bucket=self._bucket, Key=key)["ContentLength"])

    def read_bytes(self, key: str) -> bytes:
        return self._s3.get_object(Bucket=self._bucket, Key=key)["Body"].read()

    def write_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def uri(self, key: str) -> str:
        return f"s3://{self._bucket}/{key}"
