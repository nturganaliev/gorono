"""the phone code can be asked of any person, not only of administrators

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-29 12:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("second_step_on", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "second_step_on")
