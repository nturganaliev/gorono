from fastapi import APIRouter

from app.api.deps import ActiveUser, DbSession
from app.schemas.progress import NotificationOut
from app.services import notifications

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(session: DbSession, user: ActiveUser) -> list[NotificationOut]:
    return notifications.latest(session, user)


@router.get("/unread")
def count_unread(session: DbSession, user: ActiveUser) -> int:
    return notifications.unread(session, user)


@router.post("/read", status_code=204)
def mark_read(session: DbSession, user: ActiveUser) -> None:
    notifications.mark_read(session, user)
