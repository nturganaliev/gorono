"""the audit log keeps the id of a deleted school

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-28 22:00:00+00:00
"""

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | None = None
depends_on: str | None = None

NAME = op.f("fk_audit_events_school_id_schools")


def upgrade() -> None:
    op.drop_constraint(NAME, "audit_events", type_="foreignkey")


def downgrade() -> None:
    # Not checked for existing rows: the log cannot be changed, and some schools may be gone.
    op.create_foreign_key(
        NAME, "audit_events", "schools", ["school_id"], ["id"], postgresql_not_valid=True
    )
