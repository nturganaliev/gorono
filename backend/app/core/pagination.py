"""Cursor pagination, newest first, over (created_at, id)."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, tuple_
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.base import Entity


def _decode(cursor: str) -> tuple[datetime, UUID]:
    try:
        created_at, _, id_ = urlsafe_b64decode(cursor.encode()).decode().partition("|")
        return datetime.fromisoformat(created_at), UUID(id_)
    except ValueError as exc:
        raise AppError(422, "invalid_cursor", "Invalid cursor") from exc


def paginate[T: Entity](
    session: Session, query: Select[T], model: type[T], cursor: str | None, limit: int
) -> tuple[list[T], str | None]:
    if cursor:
        query = query.where(tuple_(model.created_at, model.id) < tuple_(*_decode(cursor)))
    query = query.order_by(model.created_at.desc(), model.id.desc()).limit(limit + 1)
    rows = list(session.scalars(query))
    if len(rows) <= limit:
        return rows, None
    last = rows[limit - 1]
    raw = f"{last.created_at.isoformat()}|{last.id}"
    return rows[:limit], urlsafe_b64encode(raw.encode()).decode()
