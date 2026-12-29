"""a published version nobody has answered can be withdrawn

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-29 01:00:00+00:00
"""

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | None = None
depends_on: str | None = None


def protect(events: str) -> None:
    op.execute("DROP TRIGGER survey_versions_immutable ON survey_versions")
    op.execute(
        f"CREATE TRIGGER survey_versions_immutable BEFORE {events} ON survey_versions"
        " FOR EACH ROW EXECUTE FUNCTION refuse_survey_version_change()"
    )


def upgrade() -> None:
    # Foreign keys still refuse to delete one that has answers: answers hold their assignment,
    # and the assignment holds its version.
    protect("UPDATE")


def downgrade() -> None:
    protect("UPDATE OR DELETE")
