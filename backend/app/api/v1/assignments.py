"""A person's own surveys. There is no endpoint here for reading anyone else's answers."""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import ActiveUser, DbSession
from app.schemas.assignment import AnswersInput, MyAssignment, MyAssignmentDetail, ResponseOut
from app.services import responses

router = APIRouter(prefix="/assignments", tags=["assignments"])


@router.get("")
def list_mine(session: DbSession, user: ActiveUser) -> list[MyAssignment]:
    return responses.mine(session, user)


@router.get("/{assignment_id}")
def get_mine(assignment_id: UUID, session: DbSession, user: ActiveUser) -> MyAssignmentDetail:
    return responses.detail(session, user, assignment_id)


@router.put("/{assignment_id}/draft", status_code=204)
def save_draft(
    assignment_id: UUID, data: AnswersInput, session: DbSession, user: ActiveUser
) -> None:
    responses.save_draft(session, user, assignment_id, data)


@router.post("/{assignment_id}/submit", status_code=204)
def submit(assignment_id: UUID, data: AnswersInput, session: DbSession, user: ActiveUser) -> None:
    responses.submit(session, user, assignment_id, data)


@router.get("/{assignment_id}/responses/{attempt}")
def get_response(
    assignment_id: UUID, attempt: int, session: DbSession, user: ActiveUser
) -> ResponseOut:
    return responses.submitted(session, user, assignment_id, attempt)
