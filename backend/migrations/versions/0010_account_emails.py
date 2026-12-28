"""emails about a password reset by an administrator and a corrected address

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-28 19:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | None = None
depends_on: str | None = None

TEMPLATES = [
    "VERIFY_EMAIL",
    "ACCOUNT_EXISTS",
    "RESET_PASSWORD",
    "INVITATION",
    "SURVEY_ASSIGNED",
    "SURVEY_REMINDER",
]
NEW = ["RESET_BY_ADMIN", "EMAIL_CHANGED"]


def allow(templates: list[str]) -> None:
    name = op.f("ck_email_deliveries_template")
    op.drop_constraint(name, "email_deliveries")
    op.create_check_constraint(name, "email_deliveries", sa.column("template").in_(templates))


def upgrade() -> None:
    allow([*TEMPLATES, *NEW])


def downgrade() -> None:
    op.execute("DELETE FROM email_deliveries WHERE template IN ('RESET_BY_ADMIN', 'EMAIL_CHANGED')")
    allow(TEMPLATES)
