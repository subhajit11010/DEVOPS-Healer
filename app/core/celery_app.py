"""
Celery app instance.
"""
from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "devops_healer",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Heavy nodes (LLM calls, GitHub API) can be slow; don't let a stuck worker
    # silently hold a task forever -- kill and let it retry/alert instead.
    task_time_limit=120,
    task_soft_time_limit=90,
    task_acks_late=True,           # don't ack until the task finishes -- a worker
                                    # crash mid-incident-analysis re-delivers the task
                                    # rather than silently dropping the incident
    worker_prefetch_multiplier=1,  # avoid one slow worker hoarding queued incidents
)

# Auto-discover tasks defined in app.services.tasks
celery_app.autodiscover_tasks(["app.services"])
