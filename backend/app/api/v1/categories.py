"""Included in the admin router, which admits only active Gorono administrators."""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import Admin, DbSession
from app.schemas.category import CategoryInput, CategoryListItem, CategoryOut
from app.services import categories

router = APIRouter(prefix="/categories", tags=["surveys"])


@router.get("")
def list_categories(session: DbSession) -> list[CategoryListItem]:
    return categories.every(session)


@router.post("", status_code=201)
def create_category(data: CategoryInput, session: DbSession, admin: Admin) -> CategoryOut:
    return CategoryOut.model_validate(categories.create(session, admin, data))


@router.put("/{category_id}")
def update_category(
    category_id: UUID, data: CategoryInput, session: DbSession, admin: Admin
) -> CategoryOut:
    return CategoryOut.model_validate(categories.update(session, admin, category_id, data))


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: UUID, session: DbSession, admin: Admin) -> None:
    categories.delete(session, admin, category_id)
