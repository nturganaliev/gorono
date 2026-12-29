from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Entity, enum_type
from app.models.enums import EmailStatus, EmailTemplate, Locale


class AuditEvent(Entity):
    """Append-only. `details` holds ids, roles and field names, never personal data."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_created_at_id", "created_at", "id"),
        Index("ix_audit_events_entity", "entity_type", "entity_id"),
    )

    actor_user_id: Mapped[UUID | None]
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[UUID]
    school_id: Mapped[UUID | None]  # no foreign key: the log outlives a deleted school
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class SiteSettings(Base):
    """One row at most. No row means the defaults."""

    __tablename__ = "site_settings"
    __table_args__ = (CheckConstraint("id = 1", name="one_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    second_step_required: Mapped[bool] = mapped_column(default=True, server_default=true())


class SiteText(Base):
    """A text of the site that administrators replaced. No row means the original one."""

    __tablename__ = "site_texts"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    locale: Mapped[Locale] = mapped_column(enum_type(Locale, "locale"), primary_key=True)
    text: Mapped[str] = mapped_column(String(4000))


class EmailDelivery(Entity):
    """Outbox. Refers to the user, so no address or token is copied here."""

    __tablename__ = "email_deliveries"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    template: Mapped[EmailTemplate] = mapped_column(enum_type(EmailTemplate, "template"))
    assignment_id: Mapped[UUID | None] = mapped_column(ForeignKey("survey_assignments.id"))
    status: Mapped[EmailStatus] = mapped_column(
        enum_type(EmailStatus, "status"), default=EmailStatus.PENDING
    )
    attempts: Mapped[int] = mapped_column(default=0)
    sent_at: Mapped[datetime | None]
