from uuid import UUID

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.models import SchoolMembership, User
from app.models.enums import MembershipStatus, Role, UserStatus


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


def search(
    *, status: UserStatus | None, role: Role | None, school_id: UUID | None, text: str | None
) -> Select[User]:
    query = select(User)
    if status:
        query = query.where(User.status == status)
    if role or school_id:
        query = query.join(SchoolMembership, SchoolMembership.user_id == User.id).where(
            SchoolMembership.status != MembershipStatus.ENDED
        )
        if role:
            query = query.where(SchoolMembership.role == role)
        if school_id:
            query = query.where(SchoolMembership.school_id == school_id)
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
