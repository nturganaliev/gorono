"""Categories of surveys. A change never reaches the surveys that are already there: the template
is read only when a file with questions is loaded (ADR 0022)."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Survey, SurveyCategory, User
from app.schemas.category import CategoryInput, CategoryListItem, CategoryOut
from app.services import audit


def _record(session: Session, actor: User, category: SurveyCategory, action: str) -> None:
    # The name is all the log can show once the category is gone.
    audit.record(
        session,
        action,
        "survey_category",
        category.id,
        actor=actor.id,
        school_id=None,
        name_ru=category.name_ru,
        name_ky=category.name_ky,
    )


def _save(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError(409, "category_name_taken", "This name is in use") from exc


def _locked(session: Session, category_id: UUID) -> SurveyCategory:
    category = session.get(SurveyCategory, category_id, with_for_update=True)
    if not category:
        raise AppError(404, "not_found", "Category not found")
    return category


def every(session: Session) -> list[CategoryListItem]:
    query = (
        select(SurveyCategory, func.count(Survey.id))
        .outerjoin(Survey, Survey.category_id == SurveyCategory.id)
        .group_by(SurveyCategory.id)
        .order_by(SurveyCategory.created_at, SurveyCategory.name_ru)
    )
    return [
        CategoryListItem(**CategoryOut.model_validate(category).__dict__, survey_count=count)
        for category, count in session.execute(query)
    ]


def create(session: Session, actor: User, data: CategoryInput) -> SurveyCategory:
    category = SurveyCategory(**data.model_dump())
    session.add(category)
    _save(session)
    _record(session, actor, category, "category.created")
    session.commit()
    return category


def update(session: Session, actor: User, category_id: UUID, data: CategoryInput) -> SurveyCategory:
    category = _locked(session, category_id)
    for name, value in data.model_dump().items():
        setattr(category, name, value)
    _save(session)
    _record(session, actor, category, "category.updated")
    session.commit()
    return category


def delete(session: Session, actor: User, category_id: UUID) -> None:
    """Only one that no survey has. The others can be switched off."""
    category = _locked(session, category_id)  # `chosen` waits for this lock
    if session.scalar(select(Survey.id).where(Survey.category_id == category.id).limit(1)):
        raise AppError(409, "category_used", "There are surveys of this category")
    _record(session, actor, category, "category.deleted")
    session.delete(category)
    session.commit()


def chosen(
    session: Session, category_id: UUID | None, current: SurveyCategory | None = None
) -> SurveyCategory | None:
    """For a survey. One that has been switched off stays where it is, but is not given anew."""
    if not category_id or (current and current.id == category_id):
        return current if category_id else None
    category = session.get(SurveyCategory, category_id, with_for_update={"read": True})
    if not category:
        raise AppError(422, "category_unknown", "There is no such category")
    if not category.is_active:
        raise AppError(422, "category_inactive", "The category is switched off")
    return category
