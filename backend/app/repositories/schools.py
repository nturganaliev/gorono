from uuid import UUID

from sqlalchemy import Select, select

from app.models import Place, School


def ids_within(place_id: UUID) -> Select[UUID]:
    """The schools of an oblast, a district or a village, with all the places inside it."""
    inside = select(Place.id).where(Place.id == place_id).cte(recursive=True)
    inside = inside.union(select(Place.id).where(Place.parent_id == inside.c.id))
    return select(School.id).where(School.place_id.in_(select(inside.c.id)))
