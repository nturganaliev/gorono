"""For directors and deputies: who in their school has answered. Never the answers."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import DbSession, SchoolLeader, school_leader
from app.schemas.progress import AssignmentPeople, AssignmentProgress, Reminded, StaffMember
from app.services import notifications, progress
from app.services.progress import Scope

router = APIRouter(prefix="/school", tags=["school"], dependencies=[Depends(school_leader)])


def own_school(leader: SchoolLeader) -> Scope:
    return progress.school_scope(leader)


OwnSchool = Annotated[Scope, Depends(own_school)]


@router.get("/staff")
def list_staff(session: DbSession, leader: SchoolLeader) -> list[StaffMember]:
    return progress.staff(session, leader)


@router.get("/assignments")
def list_assignments(session: DbSession, scope: OwnSchool) -> list[AssignmentProgress]:
    return progress.assignments(session, scope)


@router.get("/assignments/{assignment_id}")
def get_people(assignment_id: UUID, session: DbSession, scope: OwnSchool) -> AssignmentPeople:
    return progress.people(session, assignment_id, scope)


@router.post("/assignments/{assignment_id}/remind")
def remind(
    assignment_id: UUID, session: DbSession, scope: OwnSchool, leader: SchoolLeader
) -> Reminded:
    return Reminded(reminded=notifications.remind(session, leader, assignment_id, scope))
