"""Included in the admin router, which admits only active Gorono administrators."""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import Admin, DbSession
from app.schemas.assignment import (
    AssignmentInput,
    AssignmentOut,
    AssignmentUpdate,
    AudienceInput,
    AudienceSize,
)
from app.services import assignments

router = APIRouter(prefix="/assignments", tags=["assignments"])


@router.get("")
def list_assignments(survey_id: UUID, session: DbSession) -> list[AssignmentOut]:
    return assignments.list_for_survey(session, survey_id)


@router.post("", status_code=201)
def create_assignment(data: AssignmentInput, session: DbSession, admin: Admin) -> AssignmentOut:
    return assignments.create(session, admin, data)


@router.post("/audience")
def count_audience(data: AudienceInput, session: DbSession) -> AudienceSize:
    """How many people an assignment would reach. Changes nothing."""
    return AudienceSize(recipients=assignments.audience_size(session, data))


@router.put("/{assignment_id}")
def update_assignment(
    assignment_id: UUID, data: AssignmentUpdate, session: DbSession, admin: Admin
) -> AssignmentOut:
    return assignments.update(session, admin, assignment_id, data)
