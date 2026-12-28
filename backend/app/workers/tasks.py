from uuid import UUID

from sqlalchemy.orm import Session

from app.core.database import get_engine
from app.services import mail, monitor, notifications
from app.workers.celery_app import celery_app
from app.workers.queue import enqueue_email


@celery_app.task(  # type: ignore[untyped-decorator]
    name="send_email",
    autoretry_for=(mail.MailError,),
    retry_backoff=30,
    max_retries=5,
)
def send_email(delivery_id: str) -> None:
    with Session(get_engine()) as session:
        mail.deliver(session, UUID(delivery_id))


@celery_app.task(name="notify")  # type: ignore[untyped-decorator]
def notify() -> None:
    with Session(get_engine()) as session:
        notifications.run_scheduled(session)


@celery_app.task(name="retry_email")  # type: ignore[untyped-decorator]
def retry_email() -> None:
    with Session(get_engine()) as session:
        for delivery_id in monitor.stuck_emails(session):
            enqueue_email(delivery_id, bulk=True)


@celery_app.task(name="watch")  # type: ignore[untyped-decorator]
def watch() -> None:
    with Session(get_engine()) as session:
        monitor.watch(session)


@celery_app.task(name="purge")  # type: ignore[untyped-decorator]
def purge() -> None:
    with Session(get_engine()) as session:
        monitor.purge_expired_logins(session)
