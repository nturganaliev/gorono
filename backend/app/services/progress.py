"""Who has answered, for Gorono and for school leaders.

This module must never read `responses.answers` or `anonymous_responses`.
"""

from uuid import UUID

from sqlalchemy import ColumnElement, and_, exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.security import now
from app.models import (
    AssignmentRecipient,
    School,
    SchoolMembership,
    SurveyAssignment,
    SurveyResponse,
    User,
)
from app.models.enums import MembershipStatus, Progress, Role, UserStatus
from app.schemas.organization import PublicSchool
from app.schemas.progress import (
    AssignmentPeople,
    AssignmentProgress,
    PersonProgress,
    SchoolProgress,
    StaffMember,
)
from app.schemas.survey import Line
from app.services import notifications

Scope = ColumnElement[bool]

SUBMITTED = func.count().filter(AssignmentRecipient.attempts_used > 0)


def _staff(leader: User) -> Scope:
    """Whom a director or deputy may see: current staff of their own school."""
    membership = leader.membership
    if not membership or not membership.school_id:
        raise AppError(403, "forbidden", "Not allowed")
    scope = [
        SchoolMembership.school_id == membership.school_id,
        SchoolMembership.status == MembershipStatus.ACTIVE,
    ]
    if membership.role != Role.SCHOOL_DIRECTOR:
        scope.append(SchoolMembership.role == Role.TEACHER)
    return and_(*scope)


def school_scope(leader: User) -> Scope:
    """The same people as recipients, leaving out surveys received at another school."""
    membership = leader.membership
    staff = (
        select(SchoolMembership.user_id)
        .join(User, User.id == SchoolMembership.user_id)
        .where(_staff(leader), User.status == UserStatus.ACTIVE)
    )
    return and_(
        AssignmentRecipient.user_id.in_(staff),
        AssignmentRecipient.school_id == (membership.school_id if membership else None),
    )


def _describe(assignment: SurveyAssignment, recipients: int, submitted: int) -> AssignmentProgress:
    return AssignmentProgress(
        id=assignment.id,
        title=Line.model_validate(assignment.version.content["title"]),
        anonymity_mode=assignment.version.anonymity_mode,
        status=assignment.status,
        due_at=assignment.due_at,
        can_remind=notifications.accepts_answers(assignment) and submitted < recipients,
        recipients=recipients,
        submitted=submitted,
    )


def assignments(session: Session, scope: Scope) -> list[AssignmentProgress]:
    counts = {
        id_: (total, done)
        for id_, total, done in session.execute(
            select(AssignmentRecipient.assignment_id, func.count(), SUBMITTED)
            .where(scope)
            .group_by(AssignmentRecipient.assignment_id)
        )
    }
    query = (
        select(SurveyAssignment)
        .options(joinedload(SurveyAssignment.version))
        .where(SurveyAssignment.id.in_(list(counts)), SurveyAssignment.opens_at <= now())
        .order_by(SurveyAssignment.opens_at.desc(), SurveyAssignment.id)
    )
    return [_describe(a, *counts[a.id]) for a in session.scalars(query)]


def people(session: Session, assignment_id: UUID, scope: Scope) -> AssignmentPeople:
    draft = exists().where(
        SurveyResponse.assignment_id == AssignmentRecipient.assignment_id,
        SurveyResponse.user_id == AssignmentRecipient.user_id,
        SurveyResponse.submitted_at.is_(None),
    )
    query = (
        select(User, AssignmentRecipient.role, AssignmentRecipient.attempts_used, draft)
        .join(AssignmentRecipient, AssignmentRecipient.user_id == User.id)
        .where(AssignmentRecipient.assignment_id == assignment_id, scope)
        .order_by(User.last_name, User.first_name, User.id)
    )
    found = [
        PersonProgress(
            user_id=user.id,
            last_name=user.last_name,
            first_name=user.first_name,
            middle_name=user.middle_name,
            role=role,
            progress=(
                Progress.SUBMITTED
                if attempts
                else Progress.STARTED
                if started
                else Progress.ASSIGNED
            ),
        )
        for user, role, attempts, started in session.execute(query)
    ]
    assignment = session.get(SurveyAssignment, assignment_id)
    # The same answer for "none of your people" and "does not exist".
    if not assignment or not found:
        raise AppError(404, "not_found", "Assignment not found")
    submitted = sum(person.progress == Progress.SUBMITTED for person in found)
    return AssignmentPeople(**_describe(assignment, len(found), submitted).__dict__, people=found)


def staff(session: Session, leader: User) -> list[StaffMember]:
    recipients, submitted = func.count(AssignmentRecipient.assignment_id), SUBMITTED
    query = (
        select(User, SchoolMembership.role, recipients, submitted)
        .join(SchoolMembership, SchoolMembership.user_id == User.id)
        .outerjoin(
            AssignmentRecipient,
            and_(
                AssignmentRecipient.user_id == User.id,
                AssignmentRecipient.school_id == SchoolMembership.school_id,
                AssignmentRecipient.assignment_id.in_(
                    select(SurveyAssignment.id).where(SurveyAssignment.opens_at <= now())
                ),
            ),
        )
        .where(_staff(leader), User.status == UserStatus.ACTIVE)
        .group_by(User.id, SchoolMembership.role)
        .order_by(User.last_name, User.first_name, User.id)
    )
    return [
        StaffMember(
            user_id=user.id,
            last_name=user.last_name,
            first_name=user.first_name,
            middle_name=user.middle_name,
            role=role,
            recipients=total,
            submitted=done,
        )
        for user, role, total, done in session.execute(query)
    ]


def by_school(session: Session, assignment_id: UUID) -> list[SchoolProgress]:
    if not session.get(SurveyAssignment, assignment_id):
        raise AppError(404, "not_found", "Assignment not found")
    query = (
        select(School, func.count(), SUBMITTED)
        .select_from(AssignmentRecipient)
        .outerjoin(School, School.id == AssignmentRecipient.school_id)
        .where(AssignmentRecipient.assignment_id == assignment_id)
        .group_by(School.id)
        .order_by(School.name_ru.nulls_last())
    )
    return [
        SchoolProgress(
            school=PublicSchool.model_validate(school) if school else None,
            recipients=total,
            submitted=done,
        )
        for school, total, done in session.execute(query)
    ]
