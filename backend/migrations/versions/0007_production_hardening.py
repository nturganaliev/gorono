"""audit log is append-only; refused email addresses

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28 15:00:00+00:00
"""

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None


STATUS = op.f("ck_email_deliveries_status")


def upgrade() -> None:
    op.drop_constraint(STATUS, "email_deliveries")
    op.create_check_constraint(
        STATUS, "email_deliveries", "status IN ('PENDING', 'SENT', 'FAILED', 'REFUSED')"
    )
    op.execute("""
CREATE FUNCTION refuse_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit events cannot change';
END $$;
CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE ON audit_events
FOR EACH ROW EXECUTE FUNCTION refuse_audit_change();
""")


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_events_append_only ON audit_events")
    op.execute("DROP FUNCTION refuse_audit_change()")
    op.execute("UPDATE email_deliveries SET status = 'FAILED' WHERE status = 'REFUSED'")
    op.drop_constraint(STATUS, "email_deliveries")
    op.create_check_constraint(
        STATUS, "email_deliveries", "status IN ('PENDING', 'SENT', 'FAILED')"
    )
