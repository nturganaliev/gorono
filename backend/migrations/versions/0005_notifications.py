"""notifications

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-28 12:59:38.620621+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None


OLD_TEMPLATES = ("VERIFY_EMAIL", "ACCOUNT_EXISTS", "RESET_PASSWORD")
NEW_TEMPLATES = (*OLD_TEMPLATES, "SURVEY_ASSIGNED", "SURVEY_REMINDER")


def set_templates(templates: tuple[str, ...]) -> None:
    name = op.f("ck_email_deliveries_template")
    op.drop_constraint(name, "email_deliveries")
    op.create_check_constraint(name, "email_deliveries", sa.column("template").in_(templates))


def upgrade() -> None:
    set_templates(NEW_TEMPLATES)
    op.create_table(
        "notifications",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "SURVEY_ASSIGNED",
                "SURVEY_REMINDER",
                name="type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["survey_assignments.id"],
            name=op.f("fk_notifications_assignment_id_survey_assignments"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_notifications_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_assignment_id_user_id",
        "notifications",
        ["assignment_id", "user_id"],
        unique=False,
    )
    op.create_index(
        "ix_notifications_user_id_created_at",
        "notifications",
        ["user_id", "created_at"],
        unique=False,
    )
    op.add_column("email_deliveries", sa.Column("assignment_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_email_deliveries_assignment_id_survey_assignments"),
        "email_deliveries",
        "survey_assignments",
        ["assignment_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_email_deliveries_assignment_id_survey_assignments"),
        "email_deliveries",
        type_="foreignkey",
    )
    op.drop_column("email_deliveries", "assignment_id")
    op.drop_index("ix_notifications_user_id_created_at", table_name="notifications")
    op.drop_index("ix_notifications_assignment_id_user_id", table_name="notifications")
    op.drop_table("notifications")
    # Survey emails have no meaning to the older version.
    op.execute("DELETE FROM email_deliveries WHERE template LIKE 'SURVEY%'")
    set_templates(OLD_TEMPLATES)
