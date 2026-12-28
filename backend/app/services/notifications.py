"""Telling people about surveys they have not answered yet, in the site and by email.

A person who has answered gets nothing more, and answering itself is never recorded here.
"""

from collections.abc import Iterable
from datetime import timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, Select, case, exists, func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.security import now
from app.models import (
    AssignmentRecipient,
    Notification,
    SurveyAssignment,
    User,
)
from app.models.enums import (
    AssignmentStatus,
    EmailTemplate,
    NotificationType,
    UserStatus,
)
from app.schemas.progress import NotificationOut
from app.schemas.survey import Line
from app.services import audit, mail
from app.workers.queue import enqueue_email

NOTIFY_LOCK = 5_001
FIRST_REMINDER = timedelta(days=3)
LAST_REMINDER = timedelta(days=1)
MANUAL_INTERVAL = timedelta(hours=24)

EMAILS = {
    NotificationType.SURVEY_ASSIGNED: EmailTemplate.SURVEY_ASSIGNED,
    NotificationType.SURVEY_REMINDER: EmailTemplate.SURVEY_REMINDER,
}


def accepts_answers(assignment: SurveyAssignment) -> bool:
    moment = now()
    return (
        assignment.status == AssignmentStatus.ACTIVE
        and assignment.opens_at <= moment
        and (assignment.due_at is None or assignment.due_at > moment)
    )


def _waiting() -> Select[UUID, UUID]:
    """(assignment, person) for everyone who can answer now and has not."""
    return (
        select(AssignmentRecipient.assignment_id, AssignmentRecipient.user_id)
        .join(SurveyAssignment, SurveyAssignment.id == AssignmentRecipient.assignment_id)
        .join(User, User.id == AssignmentRecipient.user_id)
        .where(
            AssignmentRecipient.attempts_used == 0,
            User.status == UserStatus.ACTIVE,
            SurveyAssignment.status == AssignmentStatus.ACTIVE,
            SurveyAssignment.opens_at <= now(),
            or_(SurveyAssignment.due_at.is_(None), SurveyAssignment.due_at > now()),
        )
    )


def _told(*conditions: ColumnElement[bool]) -> ColumnElement[bool]:
    return exists().where(
        Notification.assignment_id == AssignmentRecipient.assignment_id,
        Notification.user_id == AssignmentRecipient.user_id,
        *conditions,
    )


def _notify(session: Session, query: Select[UUID, UUID], type_: NotificationType) -> list[UUID]:
    deliveries = []
    for assignment_id, user_id in session.execute(query).all():
        session.add(Notification(assignment_id=assignment_id, user_id=user_id, type=type_))
        deliveries.append(mail.queue(session, user_id, EMAILS[type_], assignment_id))
    session.flush()
    return deliveries


def _enqueue(deliveries: Iterable[UUID]) -> None:
    for delivery_id in deliveries:
        enqueue_email(delivery_id, bulk=True)


def run_scheduled(session: Session) -> int:
    """New surveys and approaching deadlines. Running it twice sends nothing twice."""
    if not session.scalar(select(func.pg_try_advisory_xact_lock(NOTIFY_LOCK))):
        return 0
    deliveries = _notify(
        session,
        _waiting().where(~_told(Notification.type == NotificationType.SURVEY_ASSIGNED)),
        NotificationType.SURVEY_ASSIGNED,
    )
    due = SurveyAssignment.due_at
    stage = case((due - LAST_REMINDER <= now(), due - LAST_REMINDER), else_=due - FIRST_REMINDER)
    # Any notice since the stage began counts, so nobody hears twice about the same thing.
    deliveries += _notify(
        session,
        _waiting().where(stage <= now(), ~_told(Notification.created_at >= stage)),
        NotificationType.SURVEY_REMINDER,
    )
    session.commit()
    _enqueue(deliveries)
    return len(deliveries)


def remind(session: Session, actor: User, assignment_id: UUID, scope: ColumnElement[bool]) -> int:
    """Remind those in `scope` who have not answered, each at most once in 24 hours."""
    session.execute(select(func.pg_advisory_xact_lock(NOTIFY_LOCK)))
    assignment = session.get(SurveyAssignment, assignment_id)
    reachable = select(AssignmentRecipient.user_id).where(
        AssignmentRecipient.assignment_id == assignment_id, scope
    )
    if not assignment or not session.scalar(select(reachable.exists())):
        raise AppError(404, "not_found", "Assignment not found")
    if not accepts_answers(assignment):
        raise AppError(409, "assignment_not_open", "This survey is not accepting answers")
    recently = _told(
        Notification.type == NotificationType.SURVEY_REMINDER,
        Notification.created_at > now() - MANUAL_INTERVAL,
    )
    deliveries = _notify(
        session,
        _waiting().where(AssignmentRecipient.assignment_id == assignment_id, scope, ~recently),
        NotificationType.SURVEY_REMINDER,
    )
    if deliveries:
        audit.record(
            session,
            "assignment.reminded",
            "assignment",
            assignment_id,
            actor=actor.id,
            school_id=actor.membership.school_id if actor.membership else None,
            people=len(deliveries),
        )
    session.commit()
    _enqueue(deliveries)
    return len(deliveries)


def latest(session: Session, user: User) -> list[NotificationOut]:
    query = (
        select(Notification)
        .options(joinedload(Notification.assignment).joinedload(SurveyAssignment.version))
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id)
        .limit(50)
    )
    return [
        NotificationOut(
            id=n.id,
            type=n.type,
            assignment_id=n.assignment_id,
            title=Line.model_validate(n.assignment.version.content["title"]),
            created_at=n.created_at,
            is_read=n.read_at is not None,
        )
        for n in session.scalars(query)
    ]


def unread(session: Session, user: User) -> int:
    query = select(func.count()).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    )
    return session.scalar(query) or 0


def mark_read(session: Session, user: User) -> None:
    session.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=now())
    )
    session.commit()
