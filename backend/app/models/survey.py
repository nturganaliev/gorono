from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Entity, enum_type
from app.models.enums import AnonymityMode, AssessmentType, SurveyKind, SurveyStatus


class SurveyVersion(Entity):
    """What respondents see. A database trigger refuses any UPDATE.

    Foreign keys refuse a DELETE once there are answers.
    """

    __tablename__ = "survey_versions"
    __table_args__ = (UniqueConstraint("survey_id", "version_number"),)

    survey_id: Mapped[UUID] = mapped_column(ForeignKey("surveys.id"))
    version_number: Mapped[int]
    # Copied from the survey: a later change must not affect answers already promised anonymity.
    anonymity_mode: Mapped[AnonymityMode] = mapped_column(
        enum_type(AnonymityMode, "anonymity_mode")
    )
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Scores and correct answers. Never a part of `content`, which respondents receive (ADR 0015).
    marking: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    published_by: Mapped[UUID]

    survey: Mapped["Survey"] = relationship(viewonly=True)


class Survey(Entity):
    """The lasting identity of a survey, plus the draft of its next version."""

    __tablename__ = "surveys"
    __table_args__ = (
        CheckConstraint(
            "assessment_type <> 'TEST' OR anonymity_mode = 'IDENTIFIED'", name="tests_have_names"
        ),
    )

    code: Mapped[str] = mapped_column(String(32), unique=True)
    # Chosen when it is created and never changed.
    assessment_type: Mapped[AssessmentType] = mapped_column(
        enum_type(AssessmentType, "assessment_type"), server_default=AssessmentType.SURVEY
    )
    kind: Mapped[SurveyKind] = mapped_column(enum_type(SurveyKind, "kind"))
    anonymity_mode: Mapped[AnonymityMode] = mapped_column(
        enum_type(AnonymityMode, "anonymity_mode")
    )
    status: Mapped[SurveyStatus] = mapped_column(
        enum_type(SurveyStatus, "status"), default=SurveyStatus.DRAFT
    )
    draft: Mapped[dict[str, Any]] = mapped_column(JSONB)
    marking: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # Grows on every save, so two editors cannot silently overwrite each other.
    revision: Mapped[int] = mapped_column(default=1)
    published_revision: Mapped[int | None]
    created_by: Mapped[UUID]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    versions: Mapped[list[SurveyVersion]] = relationship(
        order_by=SurveyVersion.version_number.desc(), viewonly=True, lazy="selectin"
    )
