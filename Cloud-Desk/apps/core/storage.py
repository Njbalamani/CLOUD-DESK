"""Private storage backends.

Files are never stored under a web-served media URL. Downloads always pass
through a permission-checked Django view which can optionally mint a short
lived S3 presigned URL.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import PurePosixPath

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage


class PrivateLocalStorage(FileSystemStorage):
    """Filesystem storage rooted outside the public static/media paths."""

    def __init__(self, location=None, base_url=None, **kwargs):
        location = location or settings.PRIVATE_STORAGE_ROOT
        os.makedirs(location, exist_ok=True)
        super().__init__(location=location, base_url=None, **kwargs)

    def url(self, name):
        raise NotImplementedError("Private files cannot be addressed by a public URL")


class PrivateS3Storage(Storage):
    """S3-compatible private bucket storage."""

    def __init__(self, **kwargs):
        self.bucket_name = kwargs.get("bucket_name", settings.PRIVATE_S3_BUCKET)
        self.key_prefix = kwargs.get("key_prefix", settings.PRIVATE_S3_PREFIX).strip("/")
        if not self.bucket_name:
            raise RuntimeError("AWS_STORAGE_BUCKET_NAME must be configured for S3 storage")
        self._s3_client = None

    @property
    def client(self):
        if self._s3_client is None:
            import boto3

            self._s3_client = boto3.client(
                "s3",
                region_name=settings.AWS_REGION,
                endpoint_url=os.getenv("AWS_S3_ENDPOINT_URL") or None,
                aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID") or None,
                aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY") or None,
            )
        return self._s3_client

    def _key(self, name: str) -> str:
        clean = str(name).lstrip("/")
        return f"{self.key_prefix}/{clean}" if self.key_prefix else clean

    def _open(self, name, mode="rb"):
        if mode != "rb":
            raise NotImplementedError("Only binary reads are supported for S3 objects")
        response = self.client.get_object(Bucket=self.bucket_name, Key=self._key(name))
        return ContentFile(response["Body"].read(), name=name)

    def _save(self, name, content):
        content.seek(0)
        self.client.upload_fileobj(
            Fileobj=content,
            Bucket=self.bucket_name,
            Key=self._key(name),
            ExtraArgs={"ServerSideEncryption": "AES256"},
        )
        return name

    def delete(self, name):
        if not name:
            return
        self.client.delete_object(Bucket=self.bucket_name, Key=self._key(name))

    def exists(self, name):
        if not name:
            return False
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=self._key(name))
            return True
        except Exception:
            return False

    def size(self, name):
        response = self.client.head_object(Bucket=self.bucket_name, Key=self._key(name))
        return int(response["ContentLength"])

    def url(self, name):
        raise NotImplementedError("Private files cannot be addressed by a public URL")

    def presigned_url(self, name, expires_in=None):
        ttl = expires_in or settings.PRESIGNED_URL_TTL_SECONDS
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": self._key(name)},
            ExpiresIn=ttl,
        )


def storage_name() -> str:
    return settings.STORAGES["default"]["BACKEND"]


def is_s3_storage() -> bool:
    return "S3" in storage_name()


def read_bytes(storage_key: str) -> bytes:
    from django.core.files.storage import default_storage

    with default_storage.open(storage_key, "rb") as handle:
        return handle.read()


def write_stream(stream, suggested_name: str = "") -> tuple[str, int, str]:
    """Persist a stream and return (storage_key, byte_count, sha256)."""
    import hashlib

    from django.core.files.base import File
    from django.core.files.storage import default_storage

    if hasattr(stream, "seek"):
        stream.seek(0)
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as temp:
        digest = hashlib.sha256()
        total = 0
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            if not chunk:
                break
            temp.write(chunk)
            digest.update(chunk)
            total += len(chunk)
        temp.seek(0)
        key = default_storage.save(suggested_name or "uploads/unnamed.bin", File(temp))
    return key, total, digest.hexdigest()


def build_storage_key(workspace_id, file_id, version_id, extension: str) -> str:
    ext = extension.lstrip(".").lower()[:12] or "bin"
    prefix = str(workspace_id).replace("-", "")
    shard = os.urandom(1).hex()
    return PurePosixPath(prefix, shard, str(file_id), f"{version_id}.{ext}").as_posix()
