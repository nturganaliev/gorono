from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.models import SchoolMembership, User
from app.models.enums import MembershipStatus, Role, UserStatus
from app.repositories import schools


def by_email(session: Session, email: str, *, lock: bool = False) -> User | None:
    query = select(User).where(User.email == email)
    return session.scalar(query.with_for_update() if lock else query)


def by_id_locked(session: Session, user_id: UUID) -> User | None:
    return session.scalar(select(User).where(User.id == user_id).with_for_update())


def admin_exists(session: Session) -> bool:
    query = select(SchoolMembership.id).where(
        SchoolMembership.role == Role.GORONO_ADMIN,
        SchoolMembership.status == MembershipStatus.ACTIVE,
    )
    return session.scalar(query.limit(1)) is not None


def directors(session: Session, school_id: UUID | None = None) -> Sequence[User]:
    """Everyone holding the position, a blocked person too. Those not approved yet do not."""
    query = (
        select(User)
        .join(SchoolMembership, SchoolMembership.user_id == User.id)
        .where(
            SchoolMembership.role == Role.SCHOOL_DIRECTOR,
            SchoolMembership.status == MembershipStatus.ACTIVE,
        )
        .order_by(SchoolMembership.created_at)
    )
    if school_id:
        query = query.where(SchoolMembership.school_id == school_id)
    return session.scalars(query).unique().all()


def search(
    *,
    status: UserStatus | None,
    role: Role | None,
    school_id: UUID | None,
    place_id: UUID | None,
    text: str | None,
    invited: bool = False,
) -> Select[User]:
    query = select(User)
    if status:
        query = query.where(User.status == status)
    if invited:
        query = query.where(
            User.status == UserStatus.ACTIVE,
            User.email_verified_at.is_(None),
            User.first_login_at.is_(None),
        )
    if role or school_id or place_id:
        query = query.join(SchoolMembership, SchoolMembership.user_id == User.id).where(
            SchoolMembership.status != MembershipStatus.ENDED
        )
        if role:
            query = query.where(SchoolMembership.role == role)
        if school_id:
            query = query.where(SchoolMembership.school_id == school_id)
        if place_id:
            query = query.where(SchoolMembership.school_id.in_(schools.ids_within(place_id)))
    for word in (text or "").split():
        query = query.where(
            or_(
                *(
                    column.icontains(word, autoescape=True)
                    for column in (User.last_name, User.first_name, User.middle_name, User.email)
                )
            )
        )
    return query
