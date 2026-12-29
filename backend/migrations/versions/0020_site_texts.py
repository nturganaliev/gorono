"""texts of the site that administrators replaced

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-29 18:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    locale = sa.Enum(
        "ru", "ky", name="locale", native_enum=False, create_constraint=True, length=32
    )
    op.create_table(
        "site_texts",
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("locale", locale, nullable=False),
        sa.Column("text", sa.String(length=4000), nullable=False),
        sa.PrimaryKeyConstraint("key", "locale", name=op.f("pk_site_texts")),
    )


def downgrade() -> None:
    op.drop_table("site_texts")
