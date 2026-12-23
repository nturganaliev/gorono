from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "gorono", broker=settings.redis_url.get_secret_value(), include=["app.workers.tasks"]
)
celery_app.conf.update(
    # Message times are UTC; `timezone` only drives future beat schedules (D-06).
    enable_utc=True,
    timezone=settings.timezone,
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    broker_connection_retry_on_startup=True,
)
