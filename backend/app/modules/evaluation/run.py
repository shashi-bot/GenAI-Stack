"""Run a labeled retrieval benchmark against the configured PostgreSQL database.

Usage: python -m app.modules.evaluation.run --dataset evals/support_cases.json --email you@example.com
The command indexes its fixture documents under that user if necessary and calls the
configured embedding provider; it does not fabricate a score when no key is set.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import time

from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.modules.auth.models import User
from app.modules.documents.models import Document
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.service import DocumentService
from app.integrations.storage import get_storage
from app.modules.evaluation.metrics import RetrievalCaseResult, summarize, supporting_rank
from app.modules.ingestion.service import index_document
from app.modules.retrieval.service import RetrievalService


async def run(dataset_path: Path, email: str) -> dict:
    dataset = json.loads(dataset_path.read_text())
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if not user:
            raise ValueError("Create the evaluation user through the API first")
        document_ids = []
        for relative_path in dataset["documents"]:
            path = (dataset_path.parent / relative_path).resolve()
            if not path.is_relative_to(dataset_path.parent.resolve()):
                raise ValueError("Fixture path must stay inside the dataset directory")
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            document = db.scalar(select(Document).where(
                Document.owner_id == user.id, Document.sha256 == digest, Document.status == "ready"
            ))
            if document is None:
                key = f"{user.id}/eval-{digest}{path.suffix.lower()}"
                mime = {".txt": "text/plain", ".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[path.suffix.lower()]
                get_storage().put(key, content, mime)
                document = DocumentService(DocumentRepository(db)).create_document({
                    "original_filename": path.name,
                    "storage_key": key, "file_size": len(content),
                    "content_type": mime, "sha256": digest,
                }, user.id)
                if await index_document(db, document.id, user.id) == 0:
                    raise RuntimeError("Fixture indexing failed; inspect document status")
            document_ids.append(document.id)
        retrieval = RetrievalService(db)
        k = int(dataset.get("k", 5))
        results = []
        for case in dataset["cases"]:
            started = time.monotonic()
            chunks = await retrieval.search(case["question"], user.id, document_ids, k)
            duration_ms = round((time.monotonic() - started) * 1000, 2)
            rank = supporting_rank([item.chunk_text for item in chunks], case["gold_quote"])
            results.append(RetrievalCaseResult(case["id"], rank, duration_ms))
        return {
            "dataset": str(dataset_path), "embedding_model": settings.gemini_embedding_model,
            "chunk_size": settings.chunk_size, "chunk_overlap": settings.chunk_overlap,
            "summary": summarize(results, k),
            "cases": [result.__dict__ for result in results],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.dataset, args.email)), indent=2))
