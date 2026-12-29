"""Celery configuration shared by the API publisher, workers, and Beat."""

from celery import Celery

from app.core.config import settings

celery_app = Celery("genai_stack", broker=settings.celery_broker_url,
                    include=["app.workers.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_time_limit=1800,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=3,
    broker_transport_options={"visibility_timeout": 3600},
    timezone="UTC",
    beat_schedule={
        "reconcile-document-indexing": {
            "task": "app.workers.tasks.reconcile_indexing",
            "schedule": 60.0,
        },
        "cleanup-abandoned-uploads": {
            "task": "app.workers.tasks.cleanup_uploads",
            "schedule": 300.0,
        },
    },
)
