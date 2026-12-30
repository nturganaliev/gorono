"""The first page and the page about districts: who has answered, and daily totals (ADR 0014).

Nothing here can carry an answer, or say when a particular person answered.
"""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import AssignmentStatus, Role
from app.schemas.organization import PlaceOut, PublicSchool
from app.schemas.progress import Counts
from app.schemas.survey import Line


class SurveyChoice(BaseModel):
    id: UUID
    survey_id: UUID
    title: Line
    status: AssignmentStatus
    opens_at: datetime
    due_at: datetime | None


class DayTotal(BaseModel):
    day: date
    total: int  # people who have answered by the end of the day


class Concern(StrEnum):
    SILENT_SCHOOLS = "SILENT_SCHOOLS"
    NO_DIRECTOR = "NO_DIRECTOR"
    WAITING = "WAITING"
    NOT_ENTERED = "NOT_ENTERED"


class Attention(BaseModel):
    kind: Concern
    urgent: bool
    count: int
    schools: list[PublicSchool] = []


class Today(Counts):
    surveys: list[SurveyChoice]  # those accepting answers now
    survey: SurveyChoice | None  # the one described here
    days_running: int
    days_left: int | None
    # Empty and None for an anonymous survey: the time of its answers is not kept.
    days: list[DayTotal]
    today: int | None
    yesterday: int | None
    forecast: int | None  # how many will have answered by the deadline at the present pace

    waiting: int
    waiting_days: int | None  # how long the oldest application has waited
    attention: list[Attention]


class RoleCounts(Counts):
    role: Role


class Area(Counts):
    """A district or city. Without a place: schools whose place is unknown, and the centre."""

    place: PlaceOut | None
    roles: list[RoleCounts]


class Pace(StrEnum):
    STUCK = "STUCK"
    SLOW = "SLOW"


class AreaSchool(Counts):
    school: PublicSchool
    area_id: UUID | None
    week: int | None  # new answers in seven days; None if it is not known
    pace: Pace | None


class Areas(Counts):
    surveys: list[SurveyChoice]
    survey: SurveyChoice | None
    roles: list[Role]  # everyone who received the survey, whatever the filter
    areas: list[Area]
    schools: list[AreaSchool]
