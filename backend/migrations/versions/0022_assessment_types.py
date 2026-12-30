"""surveys and knowledge tests; scores and correct answers, kept apart from the questions

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-30 12:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # The defaults fill the existing rows. Published versions are not updated: a trigger forbids it.
    op.add_column(
        "surveys",
        sa.Column(
            "assessment_type",
            sa.Enum(
                "SURVEY",
                "TEST",
                name="assessment_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="SURVEY",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "tests_have_names", "surveys", "assessment_type <> 'TEST' OR anonymity_mode = 'IDENTIFIED'"
    )
    for table in ("surveys", "survey_versions"):
        op.add_column(
            table,
            sa.Column(
                "marking",
                postgresql.JSONB(astext_type=sa.Text()),
                server_default=sa.text("'{}'::jsonb"),
                nullable=False,
            ),
        )


def downgrade() -> None:
    # Everything would silently become an ordinary survey without its scores.
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM surveys WHERE assessment_type = 'TEST' OR marking <> '{}')
               OR EXISTS (SELECT 1 FROM survey_versions WHERE marking <> '{}') THEN
                RAISE EXCEPTION 'there are tests or scores that a downgrade would lose';
            END IF;
        END $$
        """
    )
    for table in ("survey_versions", "surveys"):
        op.drop_column(table, "marking")
    op.drop_column("surveys", "assessment_type")
