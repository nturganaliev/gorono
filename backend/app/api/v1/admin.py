from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import Admin, DbSession, gorono_admin
from app.api.v1 import admin_assignments, admin_results, surveys
from app.core.errors import AppError
from app.core.pagination import paginate
from app.models import AuditEvent, School, User
from app.models.enums import Role, UserStatus
from app.repositories import users
from app.schemas.common import Page
from app.schemas.organization import (
    AuditEventOut,
    InvitationInput,
    MembershipInput,
    SchoolInput,
    SchoolOut,
    UserOut,
)
from app.schemas.results import AnswersAccessInput
from app.services import administration, audit

# The router-level check covers every endpoint, including ones added later.
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(gorono_admin)])
router.include_router(surveys.router)
router.include_router(admin_assignments.router)
router.include_router(admin_results.router)

PageLimit = Annotated[int, Query(ge=1, le=100)]


@router.get("/schools")
def list_schools(session: DbSession) -> list[SchoolOut]:
    query = select(School).order_by(School.is_active.desc(), School.name_ru)
    return [SchoolOut.model_validate(school) for school in session.scalars(query)]


@router.post("/schools", status_code=201)
def create_school(data: SchoolInput, session: DbSession, admin: Admin) -> SchoolOut:
    return SchoolOut.model_validate(administration.create_school(session, admin, data))


@router.put("/schools/{school_id}")
def update_school(
    school_id: UUID, data: SchoolInput, session: DbSession, admin: Admin
) -> SchoolOut:
    return SchoolOut.model_validate(administration.update_school(session, admin, school_id, data))


@router.get("/users")
def list_users(
    session: DbSession,
    status: UserStatus | None = None,
    role: Role | None = None,
    school_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: PageLimit = 50,
) -> Page[UserOut]:
    query = users.search(status=status, role=role, school_id=school_id, text=q)
    rows, next_cursor = paginate(session, query, User, cursor, limit)
    return Page(items=[UserOut.model_validate(row) for row in rows], next_cursor=next_cursor)


@router.post("/users", status_code=201)
def invite(data: InvitationInput, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.invite(session, admin, data))


@router.post("/users/{user_id}/invite")
def resend_invitation(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.resend_invitation(session, admin, user_id))


@router.get("/users/{user_id}")
def get_user(user_id: UUID, session: DbSession) -> UserOut:
    user = session.get(User, user_id)
    if not user:
        raise AppError(404, "not_found", "User not found")
    return UserOut.model_validate(user)


@router.post("/users/{user_id}/approve")
def approve(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.approve(session, admin, user_id))


@router.post("/users/{user_id}/reject")
def reject(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.reject(session, admin, user_id))


@router.post("/users/{user_id}/suspend")
def suspend(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.suspend(session, admin, user_id))


@router.post("/users/{user_id}/unsuspend")
def unsuspend(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.unsuspend(session, admin, user_id))


@router.put("/users/{user_id}/membership")
def change_membership(
    user_id: UUID, data: MembershipInput, session: DbSession, admin: Admin
) -> UserOut:
    return UserOut.model_validate(administration.change_membership(session, admin, user_id, data))


@router.put("/users/{user_id}/answers-access")
def set_answers_access(
    user_id: UUID, data: AnswersAccessInput, session: DbSession, admin: Admin
) -> UserOut:
    return UserOut.model_validate(
        administration.set_answers_access(session, admin, user_id, allowed=data.allowed)
    )


@router.get("/audit-events")
def list_audit_events(
    session: DbSession,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: PageLimit = 50,
) -> Page[AuditEventOut]:
    rows, next_cursor = paginate(session, select(AuditEvent), AuditEvent, cursor, limit)
    return Page(items=audit.describe(session, rows), next_cursor=next_cursor)
