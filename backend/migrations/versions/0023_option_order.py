"""the order in which a person saw the options

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-30 18:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Only named answers. anonymous_responses must never get anything like it (ADR 0005).
    op.add_column(
        "responses",
        sa.Column(
            "option_order",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM responses WHERE option_order <> '{}') THEN
                RAISE EXCEPTION 'there are answer orders that a downgrade would lose';
            END IF;
        END $$
        """
    )
    op.drop_column("responses", "option_order")
