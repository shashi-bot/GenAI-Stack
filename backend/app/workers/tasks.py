"""Celery jobs for indexing and maintenance."""

import asyncio
import logging

from celery.signals import worker_process_init

from app.core.config import settings
from app.core.db import SessionLocal
from app.modules.auth import models as auth_models  # noqa: F401 - register ORM relationships
from app.modules.chat import models as chat_models  # noqa: F401
from app.modules.documents import models as document_models  # noqa: F401
from app.modules.retrieval import models as retrieval_models  # noqa: F401
from app.core.logging import configure_logging
from app.core.observability import configure_observability
from app.integrations.storage import get_storage
from app.modules.documents.upload_service import cleanup_abandoned_uploads
from app.modules.ingestion.dispatch import reconcile_indexing
from app.modules.ingestion.service import claim_document, index_document
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@worker_process_init.connect
def setup_worker(**_kwargs):
    configure_logging(settings.log_level)
    configure_observability(service_name="genai-stack-worker")


@celery_app.task(name="app.workers.tasks.index_document")
def index_document_task(document_id: int) -> int:
    with SessionLocal() as db:
        claim = claim_document(db, document_id)
    if claim is None:
        return 0
    with SessionLocal() as db:
        return asyncio.run(index_document(db, *claim))


@celery_app.task(name="app.workers.tasks.reconcile_indexing")
def reconcile_indexing_task() -> int:
    with SessionLocal() as db:
        count = reconcile_indexing(db)
    if count:
        logger.info("index_jobs_requeued", extra={"count": count})
    return count


@celery_app.task(name="app.workers.tasks.cleanup_uploads")
def cleanup_uploads_task() -> int:
    if settings.storage_backend != "s3":
        return 0
    with SessionLocal() as db:
        count = cleanup_abandoned_uploads(db, get_storage())
    if count:
        logger.info("abandoned_uploads_deleted", extra={"count": count})
    return count
