"""Run separately from API replicas: python -m app.workers.indexer."""

import asyncio
import logging
import time

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.logging import configure_logging
from app.core.observability import configure_observability
from app.modules.ingestion.service import claim_next_document, index_document
from app.modules.documents.upload_service import cleanup_abandoned_uploads
from app.integrations.storage import get_storage


async def main() -> None:
    configure_logging(settings.log_level)
    configure_observability()
    logger = logging.getLogger(__name__)
    logger.info("index_worker_started")
    last_cleanup = 0.0
    while True:
        if settings.storage_backend == "s3" and time.monotonic() - last_cleanup >= 300:
            last_cleanup = time.monotonic()
            try:
                with SessionLocal() as db:
                    cleanup_abandoned_uploads(db, get_storage())
            except Exception:
                logger.exception("abandoned_upload_cleanup_failed")
        with SessionLocal() as db:
            claimed = claim_next_document(db)
        if claimed is None:
            await asyncio.sleep(3)
            continue
        with SessionLocal() as db:
            await index_document(db, *claimed)


if __name__ == "__main__":
    asyncio.run(main())
