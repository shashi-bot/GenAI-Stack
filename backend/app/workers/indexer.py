"""Run separately from API replicas: python -m app.workers.indexer."""

import asyncio
import logging

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.logging import configure_logging
from app.core.observability import configure_observability
from app.modules.ingestion.service import claim_next_document, index_document


async def main() -> None:
    configure_logging(settings.log_level)
    configure_observability()
    logger = logging.getLogger(__name__)
    logger.info("index_worker_started")
    while True:
        with SessionLocal() as db:
            claimed = claim_next_document(db)
        if claimed is None:
            await asyncio.sleep(3)
            continue
        with SessionLocal() as db:
            await index_document(db, *claimed)


if __name__ == "__main__":
    asyncio.run(main())
