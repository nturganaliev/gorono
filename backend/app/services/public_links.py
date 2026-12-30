"""Answering through a public link, without an account (ADR 0020).

There is nobody to check here, so the caller learns nothing but the questions. Nothing is
logged, and for an anonymous survey nothing about the visit is stored with the answer.
"""

import hashlib
from uuid import UUID

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import get_redis
from app.core.security import now
from app.models import AnonymousResponse, PublicResponse, SurveyAssignment
from app.models.enums import AnonymityMode
from app.repositories import public_answers
from app.schemas.public import PublicAnswersInput, PublicSurvey
from app.schemas.survey import SurveyContent
from app.services.option_order import arranged, order_for
from app.services.responses import GRACE, checked, require_started, time_refusal

REMEMBERED_SECONDS = 86_400


def _open(session: Session, code: str, *, started: bool) -> SurveyAssignment:
    assignment = session.scalars(
        select(SurveyAssignment).where(SurveyAssignment.public_code == code)
    ).one_or_none()
    if not assignment:
        raise AppError(404, "link_not_found", "There is no such link")
    require_started(assignment)
    refusal = time_refusal(assignment, started=started)
    if refusal:
        raise refusal
    limit = assignment.response_limit
    if limit and public_answers.counts(session, [assignment.id])[assignment.id] >= limit:
        raise AppError(409, "link_full", "This survey has enough answers")
    return assignment


def view(session: Session, code: str, visit: UUID) -> PublicSurvey:
    assignment = _open(session, code, started=False)
    content = SurveyContent.model_validate(assignment.version.content)
    due_at = assignment.due_at
    return PublicSurvey(
        content=arranged(content, order_for(content, assignment.id, visit, 1)),
        anonymity_mode=assignment.version.anonymity_mode,
        due_at=due_at,
        seconds_left=int((due_at - now()).total_seconds()) if due_at else None,
        grace_seconds=int(GRACE.total_seconds()),
        once=assignment.max_attempts == 1,
    )


def _sent_key(assignment: SurveyAssignment, visit: UUID) -> str:
    digest = hashlib.sha256(f"{assignment.id}:{visit}".encode()).hexdigest()
    return f"public-sent:{get_settings().app_env}:{digest}"


def submit(session: Session, code: str, data: PublicAnswersInput) -> None:
    # One writer per assignment, so the limit holds and closing waits for this answer.
    session.execute(
        select(SurveyAssignment.id)
        .where(SurveyAssignment.public_code == code)
        .with_for_update(key_share=True)
    )
    assignment = session.scalars(
        select(SurveyAssignment).where(SurveyAssignment.public_code == code)
    ).one_or_none()
    key = _sent_key(assignment, data.visit) if assignment else ""
    try:
        # The browser repeats a request whose reply got lost. It must not count twice, and the
        # visit must not be stored with the answer: that would mark an anonymous one.
        if key and get_redis().exists(key):
            return
    except RedisError as exc:
        raise AppError(503, "service_unavailable", "Try again later") from exc
    assignment = _open(session, code, started=True)
    version = assignment.version
    content = SurveyContent.model_validate(version.content)
    answers = checked(content, data.answers, complete=True)
    if version.anonymity_mode == AnonymityMode.ANONYMOUS:
        session.add(AnonymousResponse(assignment_id=assignment.id, answers=answers))
    elif not data.full_name:
        raise AppError(422, "name_required", "Write your full name")
    else:
        session.add(
            PublicResponse(
                assignment_id=assignment.id,
                full_name=data.full_name,
                answers=answers,
                option_order=order_for(content, assignment.id, data.visit, 1),
            )
        )
    session.flush()
    try:
        get_redis().set(key, 1, ex=REMEMBERED_SECONDS)
    except RedisError as exc:
        raise AppError(503, "service_unavailable", "Try again later") from exc
    try:
        session.commit()
    except Exception:
        get_redis().delete(key)
        raise
