"""Who has answered. Nothing here can carry an answer or the time of one."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import AnonymityMode, AssignmentStatus, NotificationType, Progress, Role
from app.schemas.organization import PublicSchool
from app.schemas.survey import Line


class Counts(BaseModel):
    recipients: int
    submitted: int


class SchoolProgress(Counts):
    school: PublicSchool | None


class AssignmentProgress(Counts):
    id: UUID
    title: Line
    anonymity_mode: AnonymityMode
    status: AssignmentStatus
    due_at: datetime | None
    can_remind: bool


class OpenSurvey(AssignmentProgress):
    survey_id: UUID


class Overview(BaseModel):
    """What needs an administrator's attention today."""

    waiting: int  # for approval
    invited: int  # and not signed in yet
    surveys: list[OpenSurvey]
    # Over the open surveys together; only schools where somebody has not answered.
    schools: list[SchoolProgress]


class PersonOut(BaseModel):
    user_id: UUID
    last_name: str
    first_name: str
    middle_name: str
    role: Role


class PersonProgress(PersonOut):
    progress: Progress


class AssignmentPeople(AssignmentProgress):
    people: list[PersonProgress]


class StaffMember(PersonOut, Counts):
    """`recipients` is the number of surveys the person received."""


class Reminded(BaseModel):
    reminded: int


class NotificationOut(BaseModel):
    id: UUID
    type: NotificationType
    assignment_id: UUID
    title: Line
    created_at: datetime
    is_read: bool
