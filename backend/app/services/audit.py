from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, School, Survey, User
from app.schemas.organization import AuditEventOut


def record(
    session: Session,
    action: str,
    entity_type: str,
    entity_id: UUID,
    *,
    actor: UUID | None,
    school_id: UUID | None = None,
    **details: Any,
) -> None:
    """Add to the caller's transaction, so the event exists only if the action does."""
    session.add(
        AuditEvent(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_user_id=actor,
            school_id=school_id,
            details=details,
        )
    )


def describe(session: Session, events: list[AuditEvent]) -> list[AuditEventOut]:
    """Add current names for display. They are looked up, never stored in the log."""
    ids = {event.entity_id for event in events} | {event.actor_user_id for event in events}
    people = {
        user.id: f"{user.last_name} {user.first_name}"
        for user in session.scalars(select(User).where(User.id.in_(ids)))
    }
    names = {id_: (name, name) for id_, name in people.items()}
    for school in session.scalars(select(School).where(School.id.in_(ids))):
        names[school.id] = (school.name_ru, school.name_ky)
    for survey in session.scalars(select(Survey).where(Survey.id.in_(ids))):
        title = survey.draft["title"]
        names[survey.id] = (
            title["ru"] or title["ky"] or survey.code,
            title["ky"] or title["ru"] or survey.code,
        )

    result = []
    for event in events:
        out = AuditEventOut.model_validate(event)
        out.actor_name = people.get(event.actor_user_id) if event.actor_user_id else None
        out.subject_name_ru, out.subject_name_ky = names.get(event.entity_id, (None, None))
        result.append(out)
    return result
