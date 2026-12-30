from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Base64Bytes, BaseModel, Field, model_validator

from app.models.enums import SCHOOLLESS_ROLES, Locale, MembershipStatus, Role, UserStatus
from app.schemas.common import (
    Address,
    Code,
    Email,
    Input,
    Name,
    OptionalName,
    Output,
    Password,
    Title,
)

MAX_IMPORT = 500

# Everyone but administrators: who may register and be asked to answer surveys.
RespondentRole = Literal[
    Role.SCHOOL_DIRECTOR,
    Role.SCHOOL_DEPUTY,
    Role.TEACHER,
    Role.SCHOOL_ORGANIZER,
    Role.DEVELOPMENT_SPECIALIST,
]


class PlaceOut(Output):
    id: UUID
    parent_id: UUID | None
    name_ru: str
    name_ky: str


class PublicSchool(Output):
    id: UUID
    name_ru: str
    name_ky: str
    place_id: UUID | None


class SchoolChoice(PublicSchool):
    address: str


class SchoolPoint(Output):
    school_id: UUID
    latitude: float
    longitude: float
    # Otherwise it is only the middle of the village or city.
    exact: bool


class SchoolOut(SchoolChoice):
    code: str
    is_active: bool
    created_at: datetime
    staff_count: int = 0  # known only in the list


class SchoolInput(Input):
    code: Code
    name_ru: Title
    name_ky: Title
    address: Address = ""
    place_id: UUID | None = None
    is_active: bool = True


class MembershipOut(Output):
    role: Role
    status: MembershipStatus
    school: PublicSchool | None
    can_view_answers: bool


class UserOut(Output):
    id: UUID
    email: str
    last_name: str
    first_name: str
    middle_name: str
    preferred_locale: Locale
    status: UserStatus
    created_at: datetime
    mfa_enabled: bool
    second_step_on: bool
    must_change_password: bool
    is_invited: bool
    can_be_deleted: bool
    is_first_admin: bool
    membership: MembershipOut | None


class SecondStepInput(Input):
    on: bool


class TemporaryPasswordInput(Input):
    change_at_login: bool = True


class TemporaryPassword(BaseModel):
    """Shown once: only its hash is stored."""

    password: str


def check_school(role: Role, school_id: UUID | None) -> None:
    if (role in SCHOOLLESS_ROLES) != (school_id is None):
        raise ValueError("school_id is required for school roles only")


class MembershipInput(Input):
    role: Role
    school_id: UUID | None = None

    @model_validator(mode="after")
    def school_matches_role(self) -> "MembershipInput":
        check_school(self.role, self.school_id)
        return self


class NewUserInput(Input):
    email: Email
    last_name: Name
    first_name: Name
    middle_name: OptionalName = ""
    role: Role
    school_id: UUID | None = None
    locale: Locale

    @model_validator(mode="after")
    def school_matches_role(self) -> "NewUserInput":
        check_school(self.role, self.school_id)
        return self


class InvitationInput(NewUserInput):
    """From a file: no administrators, one wrong line would hand a stranger everything."""

    role: RespondentRole


class PasswordedInput(NewUserInput):
    change_at_login: bool = True


class NameInput(Input):
    last_name: Name
    first_name: Name
    middle_name: OptionalName = ""


class DetailsInput(NameInput):
    email: Email


class OwnDetailsInput(DetailsInput):
    current_password: Password | None = None  # needed for a new email


class ImportRow(BaseModel):
    """One line of an Excel file as it was written. `person` only if nothing is wrong with it."""

    number: int
    name: str
    role: str
    school: str
    email: str
    problems: list[str]
    person: InvitationInput | None


class ImportInput(Input):
    people: Annotated[list[InvitationInput], Field(min_length=1, max_length=MAX_IMPORT)]


class PasswordedImportInput(ImportInput):
    change_at_login: bool = True


class Imported(BaseModel):
    invited: int


class PersonPassword(BaseModel):
    name: str
    role: Role
    school: PublicSchool | None
    email: str
    locale: Locale
    password: str


class TemporaryPasswords(BaseModel):
    """Shown once: only the hashes are stored."""

    people: list[PersonPassword]
    file: Base64Bytes  # the same list for Excel


class AuditEventOut(Output):
    id: UUID
    created_at: datetime
    actor_user_id: UUID | None
    actor_name: str | None = None
    subject_name_ru: str | None = None
    subject_name_ky: str | None = None
    action: str
    entity_type: str
    entity_id: UUID
    school_id: UUID | None
    details: dict[str, Any]
