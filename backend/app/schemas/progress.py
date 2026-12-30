"""Who has answered. Nothing here can carry an answer or the time of one."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import (
    AnonymityMode,
    AssignmentChannel,
    AssignmentStatus,
    NotificationType,
    Progress,
    Role,
)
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


class CurrentSurvey(AssignmentProgress):
    survey_id: UUID
    opens_at: datetime
    channel: AssignmentChannel  # a public link has answers but no recipients
    schools: int  # how many of them have recipients
    roles: list[Role]


class ReadySurvey(BaseModel):
    """Published, but nobody has received it yet."""

    survey_id: UUID
    title: Line


class Overview(BaseModel):
    """The surveys that go on, wait to start or wait to be assigned."""

    surveys: list[CurrentSurvey]
    planned: list[CurrentSurvey]  # not open yet
    ready: list[ReadySurvey]
    # Over the open surveys together, the furthest behind first.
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
