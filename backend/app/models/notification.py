from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.assignment import SurveyAssignment
from app.models.base import Entity, enum_type
from app.models.enums import NotificationType


class Notification(Entity):
    """Shown inside the site. The text is built from the survey, so nothing is copied here."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
        Index("ix_notifications_assignment_id_user_id", "assignment_id", "user_id"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    type: Mapped[NotificationType] = mapped_column(enum_type(NotificationType, "type"))
    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("survey_assignments.id"))
    read_at: Mapped[datetime | None]

    assignment: Mapped[SurveyAssignment] = relationship()
