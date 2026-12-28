"""invitations

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-28 18:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | None = None
depends_on: str | None = None

PURPOSES = ["VERIFY_EMAIL", "RESET_PASSWORD"]
TEMPLATES = [
    "VERIFY_EMAIL",
    "ACCOUNT_EXISTS",
    "RESET_PASSWORD",
    "SURVEY_ASSIGNED",
    "SURVEY_REMINDER",
]
NEW = "INVITATION"


def allow(table: str, column: str, values: list[str]) -> None:
    name = op.f(f"ck_{table}_{column}")
    op.drop_constraint(name, table)
    op.create_check_constraint(name, table, sa.column(column).in_(values))


def upgrade() -> None:
    allow("user_tokens", "purpose", [*PURPOSES, NEW])
    allow("email_deliveries", "template", [*TEMPLATES, NEW])


def downgrade() -> None:
    op.execute("DELETE FROM user_tokens WHERE purpose = 'INVITATION'")
    op.execute("DELETE FROM email_deliveries WHERE template = 'INVITATION'")
    allow("user_tokens", "purpose", PURPOSES)
    allow("email_deliveries", "template", TEMPLATES)
