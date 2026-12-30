"""Included in the admin router, which admits only active Gorono administrators."""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import true

from app.api.deps import Admin, DbSession
from app.models import AssignmentRecipient
from app.schemas.assignment import (
    AssignmentInput,
    AssignmentOut,
    AssignmentUpdate,
    AudienceInput,
    AudienceSize,
    PublicLinkInput,
)
from app.schemas.progress import AssignmentPeople, Reminded, SchoolProgress
from app.services import assignments, dashboards, notifications, progress

router = APIRouter(prefix="/assignments", tags=["assignments"])


@router.get("")
def list_assignments(survey_id: UUID, session: DbSession) -> list[AssignmentOut]:
    return assignments.list_for_survey(session, survey_id)


@router.post("", status_code=201)
def create_assignment(data: AssignmentInput, session: DbSession, admin: Admin) -> AssignmentOut:
    return assignments.create(session, admin, data)


@router.post("/public", status_code=201)
def create_public_link(data: PublicLinkInput, session: DbSession, admin: Admin) -> AssignmentOut:
    """A link through which anybody may answer without an account."""
    return assignments.create_public(session, admin, data)


@router.post("/audience")
def count_audience(data: AudienceInput, session: DbSession) -> AudienceSize:
    """How many people an assignment would reach. Changes nothing."""
    return AudienceSize(recipients=assignments.audience_size(session, data))


@router.put("/{assignment_id}")
def update_assignment(
    assignment_id: UUID, data: AssignmentUpdate, session: DbSession, admin: Admin
) -> AssignmentOut:
    return assignments.update(session, admin, assignment_id, data)


@router.get("/{assignment_id}/schools")
def count_by_school(assignment_id: UUID, session: DbSession) -> list[SchoolProgress]:
    return progress.by_school(session, assignment_id)


@router.get("/{assignment_id}/people")
def list_people(
    assignment_id: UUID, session: DbSession, school_id: UUID | None = None
) -> AssignmentPeople:
    """One school at a time; without `school_id`, the people who belong to no school."""
    scope = AssignmentRecipient.school_id.is_not_distinct_from(school_id)
    return progress.people(session, assignment_id, scope)


@router.post("/{assignment_id}/remind")
def remind(
    assignment_id: UUID,
    session: DbSession,
    admin: Admin,
    silent_schools: bool = False,
    place_id: UUID | None = None,
) -> Reminded:
    """Everybody who has not answered, or only schools (of a place) without a single answer."""
    scope = dashboards.silent_scope(assignment_id, place_id) if silent_schools else true()
    return Reminded(reminded=notifications.remind(session, admin, assignment_id, scope))
