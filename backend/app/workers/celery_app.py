from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "gorono", broker=settings.redis_url.get_secret_value(), include=["app.workers.tasks"]
)
celery_app.conf.update(
    # Message times are UTC; `timezone` only drives the schedule below (D-06).
    enable_utc=True,
    timezone=settings.timezone,
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        # Daytime only, so nobody gets email at night. A late run sends what an earlier missed.
        "notify": {
            "task": "notify",
            "schedule": crontab(minute="*", hour="8-20"),
            "options": {"expires": 50},
        },
        "retry_email": {"task": "retry_email", "schedule": crontab(minute="40")},
        "watch": {"task": "watch", "schedule": crontab(minute="*/15")},
        "purge": {"task": "purge", "schedule": crontab(minute="20", hour="3")},
    },
)
