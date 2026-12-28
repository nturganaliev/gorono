"""Numbered pages, newest first."""

from pydantic import BaseModel, Field
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.base import Entity


class PageParams(BaseModel):
    page: int = Field(1, ge=1, le=1_000_000)
    limit: int = Field(20, ge=1, le=100)


def paginate[T: Entity](
    session: Session, query: Select[T], model: type[T], params: PageParams
) -> tuple[list[T], int, int]:
    """The rows, how many there are on all pages, and the number of the page they are from."""
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    # Past the end, say after the last person on a page was moved, comes the last page.
    page = min(params.page, max(1, -(-total // params.limit)))
    rows = session.scalars(
        query.order_by(model.created_at.desc(), model.id.desc())
        .limit(params.limit)
        .offset((page - 1) * params.limit)
    )
    return list(rows), total, page
