"""Publish index jobs after database commits; Beat repairs missed handoffs."""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.modules.documents.models import Document
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
REQUEUE_AFTER = timedelta(minutes=5)
STALE_AFTER = timedelta(minutes=35)
INDEX_TASK = "app.workers.tasks.index_document"


def enqueue_document(db: Session, document: Document) -> bool:
    """Enqueue an eligible document; keep it pending if Redis is unavailable."""
    now = datetime.now(timezone.utc)
    enqueued_at = document.enqueued_at
    if enqueued_at is not None and enqueued_at.tzinfo is None:
        enqueued_at = enqueued_at.replace(tzinfo=timezone.utc)
    if document.status == "pending":
        if enqueued_at is not None and enqueued_at > now - REQUEUE_AFTER:
            return False
    elif document.status == "processing":
        started = document.processing_started_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if started is None or started > now - STALE_AFTER:
            return False
        if enqueued_at is not None and enqueued_at > now - REQUEUE_AFTER:
            return False
    else:
        return False
    try:
        celery_app.send_task(INDEX_TASK, args=[document.id], retry=False)
    except Exception:
        logger.exception("index_enqueue_failed", extra={"document_id": document.id})
        return False
    document.enqueued_at = now
    db.commit()
    return True


def reconcile_indexing(db: Session, limit: int = 100) -> int:
    """Requeue messages lost during a broker outage or worker crash."""
    now = datetime.now(timezone.utc)
    candidates = list(db.scalars(select(Document).where(or_(
        and_(Document.status == "pending", or_(
            Document.enqueued_at.is_(None), Document.enqueued_at < now - REQUEUE_AFTER,
        )),
        and_(Document.status == "processing",
             Document.processing_started_at < now - STALE_AFTER,
             or_(Document.enqueued_at.is_(None), Document.enqueued_at < now - REQUEUE_AFTER)),
    )).order_by(Document.id).limit(limit)))
    sent = 0
    for document in candidates:
        sent += enqueue_document(db, document)
    return sent
