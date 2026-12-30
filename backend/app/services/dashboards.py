"""The first page and the page about districts (ADR 0014).

Like `progress`, this module must never read `responses.answers` or `anonymous_responses`.
Of the time of an answer only totals leave it, and only for surveys that are not anonymous.
"""

from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, SQLColumnExpression, and_, cast, exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import now
from app.models import (
    AssignmentRecipient,
    Place,
    School,
    SchoolMembership,
    SurveyAssignment,
    SurveyResponse,
    User,
)
from app.models.enums import AnonymityMode, AssignmentChannel, MembershipStatus, Role, UserStatus
from app.repositories import schools as school_places
from app.schemas.dashboards import (
    Area,
    Areas,
    AreaSchool,
    Attention,
    Concern,
    DayTotal,
    Pace,
    RoleCounts,
    SurveyChoice,
    Today,
)
from app.schemas.organization import PlaceOut, PublicSchool
from app.schemas.survey import Line
from app.services.notifications import accepts_answers
from app.services.progress import SUBMITTED

PACE_DAYS = 3
HURRY_DAYS = 3
LONG_DAYS = 7


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def _day(moment: datetime) -> date:
    return moment.astimezone(_zone()).date()


def _opened(session: Session) -> list[SurveyAssignment]:
    """Those accepting answers first, the nearest deadline on top; then the latest ones."""
    query = (
        select(SurveyAssignment)
        .options(joinedload(SurveyAssignment.version))
        # Nobody is expected to answer a public link, and it belongs to no school.
        .where(
            SurveyAssignment.opens_at <= now(),
            SurveyAssignment.channel == AssignmentChannel.ACCOUNTS,
        )
        .order_by(SurveyAssignment.opens_at.desc(), SurveyAssignment.id)
    )
    found = session.scalars(query).all()
    current = [a for a in found if accepts_answers(a)]
    dated = sorted((a for a in current if a.due_at), key=lambda a: a.due_at or a.opens_at)
    undated = [a for a in current if not a.due_at]
    return [*dated, *undated, *(a for a in found if a not in current)]


def _choose(found: Sequence[SurveyAssignment], id_: UUID | None) -> SurveyAssignment | None:
    if not id_:
        return found[0] if found else None
    chosen = next((a for a in found if a.id == id_), None)
    if not chosen:
        raise AppError(404, "not_found", "Assignment not found")
    return chosen


def _choice(assignment: SurveyAssignment) -> SurveyChoice:
    return SurveyChoice(
        id=assignment.id,
        survey_id=assignment.version.survey_id,
        title=Line.model_validate(assignment.version.content["title"]),
        status=assignment.status,
        opens_at=assignment.opens_at,
        due_at=assignment.due_at,
    )


def _within(column: SQLColumnExpression[Any], place_id: UUID | None) -> list[ColumnElement[bool]]:
    return [column.in_(school_places.ids_within(place_id))] if place_id else []


def _first_answers(
    session: Session, assignment: SurveyAssignment, *scope: ColumnElement[bool]
) -> list[tuple[UUID | None, date, int]] | None:
    """How many people of a school answered for the first time on a day."""
    if assignment.version.anonymity_mode == AnonymityMode.ANONYMOUS:
        return None
    first = (
        select(
            AssignmentRecipient.school_id.label("school_id"),
            cast(
                func.timezone(get_settings().timezone, func.min(SurveyResponse.submitted_at)), Date
            ).label("day"),
        )
        .join(
            AssignmentRecipient,
            and_(
                AssignmentRecipient.assignment_id == SurveyResponse.assignment_id,
                AssignmentRecipient.user_id == SurveyResponse.user_id,
            ),
        )
        .where(
            SurveyResponse.assignment_id == assignment.id,
            SurveyResponse.submitted_at.is_not(None),
            *scope,
        )
        .group_by(SurveyResponse.user_id, AssignmentRecipient.school_id)
        .subquery()
    )
    query = select(first.c.school_id, first.c.day, func.count()).group_by(
        first.c.school_id, first.c.day
    )
    return [(school, day, count) for school, day, count in session.execute(query)]


def silent_scope(assignment_id: UUID, place_id: UUID | None) -> ColumnElement[bool]:
    """Recipients in schools where nobody has answered yet."""
    quiet = (
        select(AssignmentRecipient.school_id)
        .where(
            AssignmentRecipient.assignment_id == assignment_id,
            AssignmentRecipient.school_id.is_not(None),
            *_within(AssignmentRecipient.school_id, place_id),
        )
        .group_by(AssignmentRecipient.school_id)
        .having(func.max(AssignmentRecipient.attempts_used) == 0)
    )
    return AssignmentRecipient.school_id.in_(quiet)


def _schools(session: Session, *conditions: SQLColumnExpression[bool]) -> list[PublicSchool]:
    query = select(School).where(*conditions).order_by(School.name_ru, School.id)
    return [PublicSchool.model_validate(school) for school in session.scalars(query)]


def _without_director(session: Session, place_id: UUID | None) -> list[PublicSchool]:
    """Only where somebody works already: the register holds many schools not in use yet."""

    def works(*conditions: ColumnElement[bool]) -> ColumnElement[bool]:
        return exists().where(
            SchoolMembership.school_id == School.id,
            SchoolMembership.status == MembershipStatus.ACTIVE,
            *conditions,
        )

    return _schools(
        session,
        School.is_active,
        works(),
        ~works(SchoolMembership.role == Role.SCHOOL_DIRECTOR),
        *_within(School.id, place_id),
    )


def _of_place(place_id: UUID | None) -> list[ColumnElement[bool]]:
    """Users whose present or requested school is in the place."""
    if not place_id:
        return []
    return [
        exists().where(
            SchoolMembership.user_id == User.id,
            SchoolMembership.status != MembershipStatus.ENDED,
            *_within(SchoolMembership.school_id, place_id),
        )
    ]


def today(session: Session, assignment_id: UUID | None, place_id: UUID | None) -> Today:
    moment = now()
    this_day = _day(moment)
    open_ = [a for a in _opened(session) if accepts_answers(a)]
    chosen = _choose(open_, assignment_id)

    waiting, since = session.execute(
        select(
            func.count(), func.min(func.coalesce(User.email_verified_at, User.created_at))
        ).where(User.status == UserStatus.PENDING_APPROVAL, *_of_place(place_id))
    ).one()
    waiting_days = (this_day - _day(since)).days if since else None

    recipients = submitted = running = 0
    left: int | None = None
    counts: Counter[date] | None = None
    quiet: list[PublicSchool] = []
    if chosen:
        scope = _within(AssignmentRecipient.school_id, place_id)
        recipients, submitted = session.execute(
            select(func.count(), SUBMITTED).where(
                AssignmentRecipient.assignment_id == chosen.id, *scope
            )
        ).one()
        running = (this_day - _day(chosen.opens_at)).days
        left = (_day(chosen.due_at) - this_day).days if chosen.due_at else None
        first = _first_answers(session, chosen, *scope)
        if first is not None:
            counts = Counter()
            for _, day, count in first:
                counts[day] += count
        if running:  # on the first day everybody is silent
            ids = select(AssignmentRecipient.school_id).where(
                AssignmentRecipient.assignment_id == chosen.id, silent_scope(chosen.id, place_id)
            )
            quiet = _schools(session, School.id.in_(ids))

    days: list[DayTotal] = []
    forecast = None
    if counts is not None:
        total = 0
        for passed in range(running + 1):
            day = this_day - timedelta(days=running - passed)
            total += counts[day]
            days.append(DayTotal(day=day, total=total))
        if left:
            # Whole days if there are any: in the morning today says little.
            whole = min(PACE_DAYS, running)
            recent = [this_day - timedelta(days=n) for n in range(1, whole + 1)] or [this_day]
            pace = sum(counts[day] for day in recent) / len(recent)
            forecast = min(recipients, round(submitted + pace * left))

    no_director = _without_director(session, place_id)
    not_entered = session.scalar(
        select(func.count()).where(
            User.status == UserStatus.ACTIVE,
            User.email_verified_at.is_(None),
            User.first_login_at.is_(None),
            User.created_at < moment - timedelta(days=LONG_DAYS),
            *_of_place(place_id),
        )
    )
    attention = [
        Attention(
            kind=Concern.SILENT_SCHOOLS,
            urgent=running >= LONG_DAYS or (left is not None and left <= HURRY_DAYS),
            count=len(quiet),
            schools=quiet,
        ),
        Attention(
            kind=Concern.NO_DIRECTOR, urgent=True, count=len(no_director), schools=no_director
        ),
        Attention(kind=Concern.WAITING, urgent=(waiting_days or 0) >= HURRY_DAYS, count=waiting),
        Attention(kind=Concern.NOT_ENTERED, urgent=False, count=not_entered or 0),
    ]
    return Today(
        surveys=[_choice(a) for a in open_],
        survey=_choice(chosen) if chosen else None,
        recipients=recipients,
        submitted=submitted,
        days_running=running,
        days_left=left,
        days=days,
        today=None if counts is None else counts[this_day],
        yesterday=None if counts is None else counts[this_day - timedelta(days=1)],
        forecast=forecast,
        waiting=waiting,
        waiting_days=waiting_days,
        attention=sorted((a for a in attention if a.count), key=lambda a: not a.urgent),
    )


def districts(session: Session) -> dict[UUID, Place]:
    """For every place, the district or city it belongs to; an oblast stands for itself."""
    places = {place.id: place for place in session.scalars(select(Place))}

    def district(place: Place) -> Place:
        parent = places.get(place.parent_id) if place.parent_id else None
        return district(parent) if parent and parent.parent_id else place

    return {id_: district(place) for id_, place in places.items()}


def areas(session: Session, assignment_id: UUID | None, role: Role | None) -> Areas:
    found = _opened(session)
    chosen = _choose(found, assignment_id)
    surveys = [_choice(a) for a in found]
    if not chosen:
        return Areas(
            surveys=surveys, survey=None, recipients=0, submitted=0, roles=[], areas=[], schools=[]
        )
    received = AssignmentRecipient.assignment_id == chosen.id
    roles = set(session.scalars(select(AssignmentRecipient.role).where(received).distinct()))
    scope = [AssignmentRecipient.role == role] if role else []
    rows = session.execute(
        select(AssignmentRecipient.school_id, AssignmentRecipient.role, func.count(), SUBMITTED)
        .where(received, *scope)
        .group_by(AssignmentRecipient.school_id, AssignmentRecipient.role)
    ).all()
    schools = {
        school.id: school
        for school in session.scalars(
            select(School).where(School.id.in_({row[0] for row in rows if row[0]}))
        )
    }
    district_of = districts(session)

    def area_of(school_id: UUID | None) -> UUID | None:
        school = schools[school_id] if school_id else None
        return district_of[school.place_id].id if school and school.place_id else None

    by_area: defaultdict[UUID | None, dict[Role, list[int]]] = defaultdict(dict)
    by_school: defaultdict[UUID, list[int]] = defaultdict(lambda: [0, 0])
    for school_id, its_role, total, done in rows:
        cell = by_area[area_of(school_id)].setdefault(its_role, [0, 0])
        for sums in (cell, by_school[school_id]) if school_id else (cell,):
            sums[0] += total
            sums[1] += done

    week: Counter[UUID | None] | None = None
    if accepts_answers(chosen):
        first = _first_answers(session, chosen, *scope)
        if first is not None:
            week = Counter()
            for school_id, day, count in first:
                if (_day(now()) - day).days < LONG_DAYS:
                    week[school_id] += count
    left = (_day(chosen.due_at) - _day(now())).days if chosen.due_at else None
    # A young survey has had less than a week to collect answers.
    span = min(LONG_DAYS, (_day(now()) - _day(chosen.opens_at)).days + 1)

    def pace(new: int, total: int, done: int) -> Pace | None:
        if done == total or span == 1:
            return None
        if not new:
            return Pace.STUCK
        slow = left is not None and done + new / span * left < total
        return Pace.SLOW if slow else None

    places = {place.id: place for place in district_of.values()}
    listed = [
        Area(
            place=PlaceOut.model_validate(places[id_]) if id_ else None,
            recipients=sum(total for total, _ in cells.values()),
            submitted=sum(done for _, done in cells.values()),
            roles=[
                RoleCounts(role=r, recipients=cells[r][0], submitted=cells[r][1])
                for r in Role
                if r in cells
            ],
        )
        for id_, cells in by_area.items()
    ]
    return Areas(
        surveys=surveys,
        survey=_choice(chosen),
        recipients=sum(area.recipients for area in listed),
        submitted=sum(area.submitted for area in listed),
        roles=[r for r in Role if r in roles],
        areas=sorted(
            listed, key=lambda a: (a.place is None, -a.submitted / a.recipients, str(a.place))
        ),
        schools=[
            AreaSchool(
                school=PublicSchool.model_validate(schools[id_]),
                area_id=area_of(id_),
                recipients=total,
                submitted=done,
                week=None if week is None else week[id_],
                pace=None if week is None else pace(week[id_], total, done),
            )
            for id_, (total, done) in sorted(
                by_school.items(),
                key=lambda item: (item[1][1] / item[1][0], -item[1][0], schools[item[0]].name_ru),
            )
        ],
    )
