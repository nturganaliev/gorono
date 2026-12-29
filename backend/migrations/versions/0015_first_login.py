"""someone invited can also enter with a temporary password, without confirming the email

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-29 06:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("first_login_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("users", "first_login_at")
