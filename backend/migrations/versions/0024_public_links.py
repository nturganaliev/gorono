"""public links: answering without an account (ADR 0020)

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-31 06:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | None = None
depends_on: str | None = None

LINK = "(channel = 'PUBLIC') = (public_code IS NOT NULL)"
LIMIT = "response_limit IS NULL OR (response_limit > 0 AND channel = 'PUBLIC')"


def upgrade() -> None:
    table = "survey_assignments"
    # The default fills the existing rows: all of them were given to people with accounts.
    op.add_column(
        table,
        sa.Column(
            "channel",
            sa.Enum(
                "ACCOUNTS",
                "PUBLIC",
                name="channel",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="ACCOUNTS",
            nullable=False,
        ),
    )
    op.add_column(table, sa.Column("public_code", sa.String(64), nullable=True))
    op.add_column(table, sa.Column("response_limit", sa.Integer(), nullable=True))
    op.create_unique_constraint(op.f("uq_survey_assignments_public_code"), table, ["public_code"])
    op.create_check_constraint("public_has_code", table, LINK)
    op.create_check_constraint("limit_only_public", table, LIMIT)

    # Only answers with a name. Anonymous ones go to anonymous_responses, which stays as it is.
    op.create_table(
        "public_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "option_order",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["survey_assignments.id"],
            name=op.f("fk_public_responses_assignment_id_survey_assignments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_public_responses")),
    )
    op.create_index(
        op.f("ix_public_responses_assignment_id"), "public_responses", ["assignment_id"]
    )
    op.execute(
        "CREATE TRIGGER public_responses_identified_only"
        " BEFORE INSERT OR UPDATE ON public_responses"
        " FOR EACH ROW EXECUTE FUNCTION check_response_anonymity('IDENTIFIED')"
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM survey_assignments WHERE channel = 'PUBLIC') THEN
                RAISE EXCEPTION 'there are public links that a downgrade would lose';
            END IF;
        END $$
        """
    )
    op.drop_table("public_responses")
    for column in ("response_limit", "public_code", "channel"):
        op.drop_column("survey_assignments", column)
