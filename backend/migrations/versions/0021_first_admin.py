"""the administrator made on the server, whom the others cannot change

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-30 00:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_first_admin", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Only `create-admin` on the server writes this event.
    op.execute(
        """
        UPDATE users SET is_first_admin = true WHERE id = (
            SELECT u.id FROM audit_events a
            JOIN users u ON u.id::text = a.entity_id::text
            JOIN school_memberships m ON m.user_id = u.id
            WHERE a.action = 'user.admin_bootstrapped'
              AND m.role = 'GORONO_ADMIN' AND m.status = 'ACTIVE'
            ORDER BY a.created_at LIMIT 1
        )
        """
    )


def downgrade() -> None:
    op.drop_column("users", "is_first_admin")
