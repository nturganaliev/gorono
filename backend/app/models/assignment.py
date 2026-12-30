from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity, enum_type
from app.models.enums import AssignmentChannel, AssignmentStatus, Role
from app.models.survey import SurveyVersion


class AssignmentTarget(Entity):
    """One school, role or person. Schools and roles narrow each other; people are added.

    Kept when the school or person is deleted: fewer targets would mean more recipients.
    """

    __tablename__ = "assignment_targets"
    __table_args__ = (
        CheckConstraint("num_nonnulls(school_id, role, user_id) = 1", name="exactly_one"),
    )

    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("survey_assignments.id"), index=True)
    school_id: Mapped[UUID | None]
    role: Mapped[Role | None] = mapped_column(enum_type(Role, "role"))
    user_id: Mapped[UUID | None]


class SurveyAssignment(Entity):
    __tablename__ = "survey_assignments"
    __table_args__ = (
        CheckConstraint("due_at > opens_at", name="due_after_opening"),
        CheckConstraint("max_attempts > 0", name="max_attempts_positive"),
        CheckConstraint("(channel = 'PUBLIC') = (public_code IS NOT NULL)", name="public_has_code"),
        CheckConstraint(
            "response_limit IS NULL OR (response_limit > 0 AND channel = 'PUBLIC')",
            name="limit_only_public",
        ),
        Index("ix_survey_assignments_status_due_at", "status", "due_at"),
    )

    survey_version_id: Mapped[UUID] = mapped_column(ForeignKey("survey_versions.id"), index=True)
    status: Mapped[AssignmentStatus] = mapped_column(
        enum_type(AssignmentStatus, "status"), default=AssignmentStatus.ACTIVE
    )
    opens_at: Mapped[datetime]
    due_at: Mapped[datetime | None]
    max_attempts: Mapped[int | None]  # NULL: unlimited
    channel: Mapped[AssignmentChannel] = mapped_column(
        enum_type(AssignmentChannel, "channel"), server_default=AssignmentChannel.ACCOUNTS
    )
    # Readable, unlike a login token: it is made to be handed out, and is copied again later.
    public_code: Mapped[str | None] = mapped_column(String(64), unique=True)
    response_limit: Mapped[int | None]  # NULL: unlimited
    created_by: Mapped[UUID]

    version: Mapped[SurveyVersion] = relationship()
    targets: Mapped[list[AssignmentTarget]] = relationship(lazy="selectin")


class AssignmentRecipient(Base):
    """Who must answer, and how often they have. For anonymous surveys, nothing more is known."""

    __tablename__ = "assignment_recipients"

    assignment_id: Mapped[UUID] = mapped_column(
        ForeignKey("survey_assignments.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    # As they were when the survey was assigned: people change school and role later.
    school_id: Mapped[UUID | None] = mapped_column(ForeignKey("schools.id"))
    role: Mapped[Role] = mapped_column(enum_type(Role, "role"))
    attempts_used: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    assignment: Mapped[SurveyAssignment] = relationship()


class SurveyResponse(Entity):
    """An identified answer; a draft until submitted. A trigger refuses anonymous surveys."""

    __tablename__ = "responses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assignment_id", "user_id"],
            ["assignment_recipients.assignment_id", "assignment_recipients.user_id"],
            name="fk_responses_recipient",
        ),
        UniqueConstraint("assignment_id", "user_id", "attempt_number"),
    )

    assignment_id: Mapped[UUID]
    user_id: Mapped[UUID]
    attempt_number: Mapped[int]
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Option ids by question id, as the person saw them. Empty: in the order of the survey.
    option_order: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    submitted_at: Mapped[datetime | None]


class PublicResponse(Entity):
    """A named answer through a public link, saved when it is sent.

    The name is what the person typed: not verified.
    """

    __tablename__ = "public_responses"

    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("survey_assignments.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)
    option_order: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))


class AnonymousResponse(Base):
    """Deliberately has no person, time, school, role or attempt (ADR 0005). Do not add any."""

    __tablename__ = "anonymous_responses"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("survey_assignments.id"), index=True)
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)
