from base64 import b64encode
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Response
from sqlalchemy import Select, select

from app.api.deps import Admin, DbSession, gorono_admin
from app.api.v1 import admin_assignments, admin_results, categories, surveys
from app.api.v1.admin_results import MEDIA_TYPES
from app.core.errors import AppError
from app.core.pagination import PageParams, paginate
from app.models import AuditEvent, School, User
from app.models.enums import Locale, Role, UserStatus
from app.repositories import users
from app.schemas.auth import SecondStepRequiredInput, SiteSettingsOut
from app.schemas.common import Page
from app.schemas.dashboards import Areas, Today
from app.schemas.organization import (
    AuditEventOut,
    DetailsInput,
    Imported,
    ImportInput,
    ImportRow,
    MembershipInput,
    NewUserInput,
    PasswordedImportInput,
    PasswordedInput,
    PersonPassword,
    SchoolInput,
    SchoolOut,
    SecondStepInput,
    TemporaryPassword,
    TemporaryPasswordInput,
    TemporaryPasswords,
    UserOut,
)
from app.schemas.progress import Overview
from app.schemas.results import AnswersAccessInput, ExportFormat
from app.schemas.texts import TextInput, TextsOut
from app.services import (
    administration,
    audit,
    dashboards,
    export,
    progress,
    second_step,
    staff_import,
    texts,
)

# The router-level check covers every endpoint, including ones added later.
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(gorono_admin)])
router.include_router(surveys.router)
router.include_router(categories.router)
router.include_router(admin_assignments.router)
router.include_router(admin_results.router)


@router.get("/overview")
def overview(session: DbSession) -> Overview:
    return progress.overview(session)


@router.get("/today")
def today(
    session: DbSession, assignment_id: UUID | None = None, place_id: UUID | None = None
) -> Today:
    return dashboards.today(session, assignment_id, place_id)


@router.get("/areas")
def areas(session: DbSession, assignment_id: UUID | None = None, role: Role | None = None) -> Areas:
    return dashboards.areas(session, assignment_id, role)


@router.get("/settings")
def site_settings(session: DbSession) -> SiteSettingsOut:
    return SiteSettingsOut(second_step_required=second_step.is_required(session))


@router.put("/settings/second-step")
def require_second_step(
    data: SecondStepRequiredInput, session: DbSession, admin: Admin
) -> SiteSettingsOut:
    second_step.set_required(session, admin, data.required, data.code)
    return site_settings(session)


@router.get("/texts")
def site_texts(session: DbSession) -> TextsOut:
    return texts.everything(session)


@router.put("/texts")
def change_text(data: TextInput, session: DbSession, admin: Admin) -> TextsOut:
    texts.change(session, admin, data)
    return texts.everything(session)


@router.get("/schools")
def list_schools(session: DbSession) -> list[SchoolOut]:
    query = select(School).order_by(School.is_active.desc(), School.name_ru)
    staff = administration.staff_counts(session)
    return [
        SchoolOut.model_validate(school).model_copy(update={"staff_count": staff.get(school.id, 0)})
        for school in session.scalars(query)
    ]


@router.post("/schools", status_code=201)
def create_school(data: SchoolInput, session: DbSession, admin: Admin) -> SchoolOut:
    return SchoolOut.model_validate(administration.create_school(session, admin, data))


@router.put("/schools/{school_id}")
def update_school(
    school_id: UUID, data: SchoolInput, session: DbSession, admin: Admin
) -> SchoolOut:
    return SchoolOut.model_validate(administration.update_school(session, admin, school_id, data))


@router.delete("/schools/{school_id}", status_code=204)
def delete_school(school_id: UUID, session: DbSession, admin: Admin) -> None:
    administration.delete_school(session, admin, school_id)


class Filter:
    """Whom the list of users shows."""

    def __init__(
        self,
        role: Role | None = None,
        school_id: UUID | None = None,
        place_id: UUID | None = None,
        q: Annotated[str | None, Query(max_length=100)] = None,
    ) -> None:
        self.role = role
        self.school_id = school_id
        self.place_id = place_id
        self.text = q

    def query(self, *, status: UserStatus | None = None, invited: bool) -> Select[User]:
        return users.search(
            status=status,
            role=self.role,
            school_id=self.school_id,
            place_id=self.place_id,
            text=self.text,
            invited=invited,
        )


@router.get("/users")
def list_users(
    session: DbSession,
    pages: Annotated[PageParams, Depends()],
    chosen: Annotated[Filter, Depends()],
    status: UserStatus | None = None,
    invited: bool = False,
) -> Page[UserOut]:
    query = chosen.query(status=status, invited=invited)
    rows, total, page = paginate(session, query, User, pages)
    return Page(items=[UserOut.model_validate(row) for row in rows], total=total, page=page)


@router.post("/users", status_code=201)
def invite(data: NewUserInput, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.invite(session, admin, data))


@router.post("/users/with-password", status_code=201)
def add_with_password(
    data: PasswordedInput, session: DbSession, admin: Admin, response: Response
) -> TemporaryPassword:
    response.headers["Cache-Control"] = "no-store"
    password = administration.add_with_password(
        session, admin, data, change_at_login=data.change_at_login
    )
    return TemporaryPassword(password=password)


@router.get("/users/import/template", response_class=Response)
def import_template(session: DbSession, locale: Locale = Locale.ru) -> Response:
    return Response(
        staff_import.template(session, locale), media_type=MEDIA_TYPES[ExportFormat.XLSX]
    )


@router.post("/users/import/check")
def check_import(
    session: DbSession,
    file: Annotated[bytes, Body(media_type="application/octet-stream")],
    locale: Locale = Locale.ru,
) -> list[ImportRow]:
    return staff_import.check(session, file, locale)


@router.post("/users/import", status_code=201)
def import_people(data: ImportInput, session: DbSession, admin: Admin) -> Imported:
    return Imported(invited=administration.invite_many(session, admin, data.people))


@router.post("/users/import/with-passwords", status_code=201)
def import_with_passwords(
    data: PasswordedImportInput,
    session: DbSession,
    admin: Admin,
    response: Response,
    locale: Locale = Locale.ru,
) -> TemporaryPasswords:
    people = administration.add_many_with_passwords(
        session, admin, data.people, change_at_login=data.change_at_login
    )
    return _once(people, locale, response)


@router.post("/users/invitations")
def resend_invitations(
    chosen: Annotated[Filter, Depends()], session: DbSession, admin: Admin
) -> Imported:
    """To everyone in the list who has not signed in yet."""
    query = chosen.query(invited=True)
    return Imported(invited=administration.resend_invitations(session, admin, query))


@router.post("/users/temporary-passwords")
def set_temporary_passwords(
    data: TemporaryPasswordInput,
    chosen: Annotated[Filter, Depends()],
    session: DbSession,
    admin: Admin,
    response: Response,
    locale: Locale = Locale.ru,
) -> TemporaryPasswords:
    people = administration.set_temporary_passwords(
        session, admin, chosen.query(invited=True), change_at_login=data.change_at_login
    )
    return _once(people, locale, response)


def _once(people: list[PersonPassword], locale: Locale, response: Response) -> TemporaryPasswords:
    response.headers["Cache-Control"] = "no-store"
    file = b64encode(export.passwords(people, locale))
    return TemporaryPasswords(people=people, file=file)


@router.post("/users/{user_id}/invite")
def resend_invitation(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.resend_invitation(session, admin, user_id))


@router.post("/users/{user_id}/password-reset")
def send_password_reset(user_id: UUID, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.send_password_reset(session, admin, user_id))


@router.put("/users/{user_id}/second-step")
def set_second_step(
    user_id: UUID, data: SecondStepInput, session: DbSession, admin: Admin
) -> UserOut:
    return UserOut.model_validate(
        administration.set_second_step(session, admin, user_id, on=data.on)
    )


@router.post("/users/{user_id}/temporary-password")
def set_temporary_password(
    user_id: UUID,
    data: TemporaryPasswordInput,
    session: DbSession,
    admin: Admin,
    response: Response,
) -> TemporaryPassword:
    response.headers["Cache-Control"] = "no-store"
    password = administration.set_temporary_password(
        session, admin, user_id, change_at_login=data.change_at_login
    )
    return TemporaryPassword(password=password)


@router.get("/users/{user_id}")
def get_user(user_id: UUID, session: DbSession) -> UserOut:
    user = session.get(User, user_id)
    if not user:
        raise AppError(404, "not_found", "User not found")
    return UserOut.model_validate(user)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: UUID, session: DbSession, admin: Admin) -> None:
    administration.delete(session, admin, user_id)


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


@router.put("/users/{user_id}/details")
def correct_details(user_id: UUID, data: DetailsInput, session: DbSession, admin: Admin) -> UserOut:
    return UserOut.model_validate(administration.correct_details(session, admin, user_id, data))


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
    session: DbSession, pages: Annotated[PageParams, Depends()]
) -> Page[AuditEventOut]:
    rows, total, page = paginate(session, select(AuditEvent), AuditEvent, pages)
    return Page(items=audit.describe(session, rows), total=total, page=page)
