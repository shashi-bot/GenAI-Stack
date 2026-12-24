"""Durable document indexing using database status as the work queue."""

from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session
from opentelemetry import trace

from app.core.config import settings
from app.integrations.gemini import GeminiProvider
from app.integrations.storage import Storage, get_storage
from app.modules.documents.models import Document
from app.modules.documents.service import DocumentService
from app.modules.retrieval.models import DocumentEmbedding
from app.modules.retrieval.service import split_text

logger = logging.getLogger(__name__)
CHUNKING_VERSION = "page-v1"


def claim_next_document(db: Session) -> tuple[int, int] | None:
    """Claim one pending document; stale processing jobs become retryable."""
    stale_before = datetime.now(timezone.utc) - timedelta(minutes=30)
    document = db.scalar(
        select(Document).where(or_(
            Document.status == "pending",
            and_(Document.status == "processing", Document.processing_started_at < stale_before),
        )).order_by(Document.id).with_for_update(skip_locked=True).limit(1)
    )
    if document is None:
        return None
    document.status = "processing"
    document.processing_started_at = datetime.now(timezone.utc)
    document.attempts += 1
    identity = (document.id, document.owner_id)
    db.commit()
    return identity


async def index_document(db: Session, document_id: int, owner_id: int,
                         provider: GeminiProvider | None = None, storage: Storage | None = None) -> int:
    """Index a claimed document. A failed attempt remains visible for manual retry."""
    document = db.scalar(select(Document).where(Document.id == document_id, Document.owner_id == owner_id))
    if document is None:
        return 0
    provider = provider or GeminiProvider()
    storage = storage or get_storage()
    try:
        with storage.materialize(document.storage_key) as file_path:
            pages = DocumentService.extract_pages(str(file_path), document.content_type)
        if len(pages) > settings.max_document_pages:
            raise ValueError("Document exceeds page limit")
        chunks = [(page_number, chunk) for page_number, text in pages
                  for chunk in split_text(text, settings.chunk_size, settings.chunk_overlap)]
        if not chunks:
            raise ValueError("No extractable text")
        if len(chunks) > settings.max_document_chunks:
            raise ValueError("Document exceeds chunk limit")
        vectors = []
        for start in range(0, len(chunks), 20):
            batch = [chunk for _, chunk in chunks[start:start + 20]]
            with trace.get_tracer(__name__).start_as_current_span("embedding.batch") as span:
                span.set_attribute("chunk.count", len(batch))
                vectors.extend(await provider.embed(batch))
        if len(vectors) != len(chunks) or any(len(vector) != 768 for vector in vectors):
            raise ValueError("Embedding shape mismatch")
        db.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == document_id).delete()
        db.add_all(DocumentEmbedding(
            document_id=document_id, chunk_index=index, page_number=page,
            chunk_text=text, vector=vector, embedding_model=settings.gemini_embedding_model,
            chunking_version=CHUNKING_VERSION,
        ) for index, ((page, text), vector) in enumerate(zip(chunks, vectors)))
        document.status = "ready"
        document.error_code = None
        document.page_count = len(pages)
        document.indexed_at = datetime.now(timezone.utc)
        db.commit()
        return len(chunks)
    except Exception as exc:
        db.rollback()
        failed = db.get(Document, document_id)
        if failed is not None:
            failed.status = "failed"
            failed.error_code = type(exc).__name__
            db.commit()
        logger.error("document_index_failed")
        if settings.sentry_dsn:
            from sentry_sdk import logger as sentry_logger
            sentry_logger.error("document_index_failed", attributes={"error_type": type(exc).__name__})
        return 0
