"""Private document storage with local and S3 implementations."""

from contextlib import contextmanager
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator, Protocol

import boto3
from botocore.config import Config

from app.core.config import settings


class Storage(Protocol):
    def put(self, key: str, content: bytes, content_type: str) -> None: ...
    def delete(self, key: str) -> None: ...
    def materialize(self, key: str) -> Iterator[Path]: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise ValueError("Invalid storage key")
        return path

    def put(self, key: str, content: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    @contextmanager
    def materialize(self, key: str) -> Iterator[Path]:
        yield self._path(key)


class S3Storage:
    def __init__(self, bucket: str, region: str, client=None):
        if not bucket:
            raise ValueError("S3_BUCKET must be configured")
        self.bucket = bucket
        self.client = client or boto3.client(
            "s3", region_name=region,
            config=Config(retries={"mode": "standard", "total_max_attempts": 3},
                          connect_timeout=5, read_timeout=30),
        )

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.client.upload_fileobj(
            BytesIO(content), self.bucket, key,
            ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"},
        )

    def presign_upload(self, key: str, content_type: str, max_size: int) -> dict:
        return self.client.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type, "x-amz-server-side-encryption": "AES256"},
            Conditions=[{"Content-Type": content_type},
                        {"x-amz-server-side-encryption": "AES256"},
                        ["content-length-range", 1, max_size + 4096]],
            ExpiresIn=300,
        )

    def presign_download(self, key: str) -> str:
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=300,
        )

    def head(self, key: str) -> dict:
        return self.client.head_object(Bucket=self.bucket, Key=key)

    def copy_verified(self, source_key: str, target_key: str, etag: str) -> None:
        self.client.copy_object(
            Bucket=self.bucket, Key=target_key,
            CopySource={"Bucket": self.bucket, "Key": source_key},
            CopySourceIfMatch=etag,
            ServerSideEncryption="AES256",
        )

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    @contextmanager
    def materialize(self, key: str) -> Iterator[Path]:
        with TemporaryDirectory(prefix="genai-document-") as directory:
            path = Path(directory) / "document"
            self.client.download_file(self.bucket, key, str(path))
            yield path


@lru_cache(maxsize=8)
def _storage(backend: str, directory: str, bucket: str | None, region: str) -> Storage:
    if backend == "local":
        return LocalStorage(Path(directory))
    if backend == "s3":
        return S3Storage(bucket or "", region)
    raise ValueError("Unsupported storage backend")


def get_storage() -> Storage:
    return _storage(settings.storage_backend, settings.upload_directory,
                    settings.s3_bucket, settings.aws_region)
