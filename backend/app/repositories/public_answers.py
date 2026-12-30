"""How many answers have come through a public link. Only counts: never what is in them."""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.models import AnonymousResponse, PublicResponse, SurveyAssignment
from app.models.enums import AssignmentChannel

IS_PUBLIC = SurveyAssignment.channel == AssignmentChannel.PUBLIC


def answer_count() -> ColumnElement[int]:
    """For a query over assignments."""
    found = [
        select(func.count())
        .where(model.assignment_id == SurveyAssignment.id)
        .correlate(SurveyAssignment)
        .scalar_subquery()
        for model in (AnonymousResponse, PublicResponse)
    ]
    return found[0] + found[1]


def counts(session: Session, ids: Collection[UUID]) -> dict[UUID, int]:
    query = select(SurveyAssignment.id, answer_count()).where(
        IS_PUBLIC, SurveyAssignment.id.in_(ids)
    )
    return {id_: count for id_, count in session.execute(query)}
