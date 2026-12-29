"""people and schools can be deleted (ADR 0011)

The log, surveys and assignments keep the bare identifier of whoever made them, and an assignment
keeps the identifier of a deleted school: without it the survey would go to every school.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-29 13:00:00+00:00
"""

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | None = None
depends_on: str | None = None

LINKS = (
    ("audit_events", "actor_user_id", "users"),
    ("school_memberships", "approved_by", "users"),
    ("surveys", "created_by", "users"),
    ("survey_versions", "published_by", "users"),
    ("survey_assignments", "created_by", "users"),
    ("assignment_targets", "user_id", "users"),
    ("assignment_targets", "school_id", "schools"),
)


def upgrade() -> None:
    for table, column, parent in LINKS:
        op.drop_constraint(op.f(f"fk_{table}_{column}_{parent}"), table, type_="foreignkey")


def downgrade() -> None:
    # Rows that already point to somebody deleted stay as they are.
    for table, column, parent in LINKS:
        op.create_foreign_key(
            op.f(f"fk_{table}_{column}_{parent}"),
            table,
            parent,
            [column],
            ["id"],
            postgresql_not_valid=True,
        )
