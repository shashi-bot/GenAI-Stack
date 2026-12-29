"""The database state and broker handoff remain safe under duplicate/lost tasks."""

import hashlib
from datetime import datetime, timedelta, timezone

from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import AuthService
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.service import DocumentService
from app.modules.ingestion.dispatch import enqueue_document, reconcile_indexing
from app.modules.ingestion.service import claim_document
from app.workers import tasks


def _document(db):
    user = AuthService(AuthRepository(db)).register("queue@example.com", "strong-password")
    return DocumentService(DocumentRepository(db)).create_document({
        "original_filename": "queue.txt", "storage_key": "queue.txt",
        "file_size": 4, "content_type": "text/plain",
        "sha256": hashlib.sha256(b"text").hexdigest(),
    }, user.id)


def test_failed_publish_is_repaired_and_duplicate_task_does_not_reprocess(db, monkeypatch):
    document = _document(db)
    sent = []

    def unavailable(*_args, **_kwargs):
        raise ConnectionError("broker unavailable")

    monkeypatch.setattr("app.modules.ingestion.dispatch.celery_app.send_task", unavailable)
    assert enqueue_document(db, document) is False
    assert document.status == "pending"
    assert document.enqueued_at is None

    monkeypatch.setattr("app.modules.ingestion.dispatch.celery_app.send_task",
                        lambda name, args, **kwargs: sent.append((name, args)))
    assert reconcile_indexing(db) == 1
    assert sent == [("app.workers.tasks.index_document", [document.id])]
    assert reconcile_indexing(db) == 0

    class SessionContext:
        def __enter__(self):
            return db

        def __exit__(self, *_args):
            return False

    processed = []

    async def fake_index(_db, document_id, owner_id):
        processed.append((document_id, owner_id))
        document.status = "ready"
        db.commit()
        return 1

    monkeypatch.setattr(tasks, "SessionLocal", SessionContext)
    monkeypatch.setattr(tasks, "index_document", fake_index)
    assert tasks.index_document_task.run(document.id) == 1
    assert tasks.index_document_task.run(document.id) == 0
    assert processed == [(document.id, document.owner_id)]


def test_stale_claim_can_be_requeued_after_worker_loss(db, monkeypatch):
    document = _document(db)
    assert claim_document(db, document.id) == (document.id, document.owner_id)
    assert claim_document(db, document.id) is None
    document.processing_started_at = datetime.now(timezone.utc) - timedelta(minutes=36)
    document.enqueued_at = datetime.now(timezone.utc) - timedelta(minutes=36)
    db.commit()
    sent = []
    monkeypatch.setattr("app.modules.ingestion.dispatch.celery_app.send_task",
                        lambda name, args, **kwargs: sent.append(args))
    assert reconcile_indexing(db) == 1
    assert sent == [[document.id]]
    assert claim_document(db, document.id) == (document.id, document.owner_id)
    assert document.attempts == 2
