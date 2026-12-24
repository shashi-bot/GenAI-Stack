"""Browser-to-S3 upload lifecycle; only verified objects enter the indexing queue."""

import hashlib
import hmac
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.storage import S3Storage
from app.modules.documents.models import Document
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.schemas import UploadInitiate
from app.modules.documents.service import DocumentService

logger = logging.getLogger(__name__)
ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


class UploadRejected(ValueError):
    pass


def validate_upload(filename: str, content_type: str, size: int) -> str:
    suffix = ALLOWED_TYPES.get(content_type)
    if not suffix or Path(filename).suffix.lower() != suffix:
        raise UploadRejected("Unsupported document type")
    if size < 1 or size > settings.max_file_size:
        raise UploadRejected("File size must be between 1 byte and 10 MB")
    return filename.replace("\\", "/").split("/")[-1][:255]


class UploadService:
    def __init__(self, db: Session, storage: S3Storage):
        self.db = db
        self.storage = storage
        self.documents = DocumentService(DocumentRepository(db))

    def initiate(self, owner_id: int, request: UploadInitiate) -> tuple[Document, dict]:
        name = validate_upload(request.filename, request.content_type, request.file_size)
        suffix = ALLOWED_TYPES[request.content_type]
        key = f"staging/{owner_id}/{uuid.uuid4()}{suffix}"
        instructions = self.storage.presign_upload(key, request.content_type, settings.max_file_size)
        document = self.documents.create_document({
            "original_filename": name,
            "storage_key": key,
            "file_size": request.file_size,
            "content_type": request.content_type,
            "sha256": request.sha256,
        }, owner_id, status="uploading")
        return document, instructions

    def complete(self, owner_id: int, document_id: int) -> Document:
        document = self.documents.get_document(document_id, owner_id)
        if document is None:
            raise LookupError("Document not found")
        if document.status in ("pending", "processing", "ready") and not document.storage_key.startswith("staging/"):
            return document
        if document.status != "uploading":
            raise UploadRejected("Document is not waiting for an upload")
        try:
            metadata = self.storage.head(document.storage_key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                raise UploadRejected("Upload has not reached storage") from exc
            raise
        if (metadata.get("ContentLength") != document.file_size
                or metadata["ContentLength"] > settings.max_file_size
                or metadata.get("ContentType") != document.content_type):
            self._discard(document)
            raise UploadRejected("Uploaded file does not match its declared size or type")
        with self.storage.materialize(document.storage_key) as path:
            with path.open("rb") as content:
                actual_hash = hashlib.file_digest(content, "sha256").hexdigest()
        if not hmac.compare_digest(actual_hash, document.sha256):
            self._discard(document)
            raise UploadRejected("Uploaded file checksum does not match")
        source_key = document.storage_key
        final_key = source_key.removeprefix("staging/")
        self.storage.copy_verified(source_key, final_key, metadata["ETag"])
        document.storage_key = final_key
        document.status = "pending"
        document.error_code = None
        saved = self.documents.repository.save(document)
        try:
            self.storage.delete(source_key)
        except Exception:
            logger.warning("staged_upload_cleanup_failed", extra={"document_id": document_id})
        return saved

    def _discard(self, document: Document) -> None:
        self.storage.delete(document.storage_key)
        document.error_code = "UploadRejected"
        self.documents.repository.save(document)


def cleanup_abandoned_uploads(db: Session, storage: S3Storage) -> int:
    """Remove reservations older than one hour; signed forms expire after five minutes."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
    abandoned = list(db.scalars(select(Document).where(
        Document.status == "uploading", Document.created_at < cutoff,
    ).limit(100)))
    for document in abandoned:
        storage.delete(document.storage_key)
        db.delete(document)
    db.commit()
    return len(abandoned)
