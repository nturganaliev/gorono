"""answers access

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-28 14:30:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None

CHECK = op.f("ck_school_memberships_answers_for_gorono_only")


def upgrade() -> None:
    op.add_column(
        "school_memberships",
        sa.Column("can_view_answers", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_check_constraint(
        CHECK, "school_memberships", "NOT can_view_answers OR role = 'GORONO_ADMIN'"
    )


def downgrade() -> None:
    op.drop_constraint(CHECK, "school_memberships")
    op.drop_column("school_memberships", "can_view_answers")
