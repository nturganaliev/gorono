from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity, enum_type
from app.models.enums import Locale, MembershipStatus, Role, UserStatus


class Place(Entity):
    """An oblast; a district or city in it; a village in a district."""

    __tablename__ = "places"
    __table_args__ = (UniqueConstraint("parent_id", "name_ru"),)

    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("places.id"))
    name_ru: Mapped[str] = mapped_column(String(100))
    name_ky: Mapped[str] = mapped_column(String(100))
    # The middle of the village or city, where it is known.
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]


class SchoolLocation(Base):
    """Where the school with this register code stands, also for schools not loaded yet."""

    __tablename__ = "school_locations"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    latitude: Mapped[float]
    longitude: Mapped[float]


class School(Entity):
    __tablename__ = "schools"

    code: Mapped[str] = mapped_column(String(32), unique=True)
    name_ru: Mapped[str] = mapped_column(String(255))
    name_ky: Mapped[str] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(String(500), default="")
    # The village, or the city or district if the village is not known.
    place_id: Mapped[UUID | None] = mapped_column(ForeignKey("places.id"))
    is_active: Mapped[bool] = mapped_column(default=True)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class SchoolMembership(Entity):
    """A user's role. History is kept: a change ends one row and adds another."""

    __tablename__ = "school_memberships"
    __table_args__ = (
        CheckConstraint(
            "(role IN ('GORONO_ADMIN', 'DEVELOPMENT_SPECIALIST')) = (school_id IS NULL)",
            name="school_matches_role",
        ),
        CheckConstraint(
            "NOT can_view_answers OR role = 'GORONO_ADMIN'", name="answers_for_gorono_only"
        ),
        Index(
            "uq_school_memberships_current_user",
            "user_id",
            unique=True,
            postgresql_where=text("status <> 'ENDED'"),
        ),
        Index("ix_school_memberships_scope", "school_id", "role", "status"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    school_id: Mapped[UUID | None] = mapped_column(ForeignKey("schools.id"))
    role: Mapped[Role] = mapped_column(enum_type(Role, "role"))
    status: Mapped[MembershipStatus] = mapped_column(enum_type(MembershipStatus, "status"))
    # Individual answers of surveys that are not anonymous. Ends with the role, as the row does.
    can_view_answers: Mapped[bool] = mapped_column(default=False, server_default=false())
    approved_by: Mapped[UUID | None]
    approved_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]

    school: Mapped[School | None] = relationship(lazy="joined")


class User(Entity):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        Index("ix_users_status_created_at", "status", "created_at"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    last_name: Mapped[str] = mapped_column(String(100))
    first_name: Mapped[str] = mapped_column(String(100))
    middle_name: Mapped[str] = mapped_column(String(100), default="")
    preferred_locale: Mapped[Locale] = mapped_column(enum_type(Locale, "preferred_locale"))
    status: Mapped[UserStatus] = mapped_column(enum_type(UserStatus, "status"))
    email_verified_at: Mapped[datetime | None]
    # Empty for those who entered before 2026-12-29: their email is confirmed instead.
    first_login_at: Mapped[datetime | None]
    # Somebody else knows the password: nothing works until the person replaces it.
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The second sign-in step. A new phone's secret waits in `pending` until it proves it works.
    mfa_secret: Mapped[str | None] = mapped_column(String(32))
    mfa_pending_secret: Mapped[str | None] = mapped_column(String(32))
    mfa_last_step: Mapped[int] = mapped_column(BigInteger, server_default="0", default=0)
    # Asked of this person whatever the role: their own choice or an administrator's.
    second_step_on: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Made on the server. Nobody but this person changes the account.
    is_first_admin: Mapped[bool] = mapped_column(default=False, server_default=false())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    # The one row that is not ENDED; the partial unique index guarantees at most one.
    membership: Mapped[SchoolMembership | None] = relationship(
        primaryjoin=(
            "and_(User.id == foreign(SchoolMembership.user_id), SchoolMembership.status != 'ENDED')"
        ),
        viewonly=True,
        uselist=False,
        lazy="selectin",
    )

    @property
    def is_invited(self) -> bool:
        """Added by an administrator and has not entered yet."""
        return self.status == UserStatus.ACTIVE and self.can_be_deleted

    @property
    def can_be_deleted(self) -> bool:
        """Never entered, so there is nothing of theirs to lose."""
        return self.email_verified_at is None and self.first_login_at is None

    @property
    def mfa_enabled(self) -> bool:
        return self.mfa_secret is not None
