"""assignments and responses

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-24 06:47:06.736820+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None


OLD_ROLES = ("GORONO_ADMIN", "SCHOOL_DIRECTOR", "SCHOOL_DEPUTY", "TEACHER")
NEW_ROLES = (*OLD_ROLES, "SCHOOL_ORGANIZER", "DEVELOPMENT_SPECIALIST")

# Answers can only go where the survey's promise of anonymity allows.
ANONYMITY = """
CREATE FUNCTION check_response_anonymity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT v.anonymity_mode FROM survey_assignments a
        JOIN survey_versions v ON v.id = a.survey_version_id
        WHERE a.id = NEW.assignment_id) IS DISTINCT FROM TG_ARGV[0] THEN
        RAISE EXCEPTION '% does not accept answers to this survey', TG_TABLE_NAME;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER responses_identified_only BEFORE INSERT OR UPDATE ON responses
FOR EACH ROW EXECUTE FUNCTION check_response_anonymity('IDENTIFIED');
CREATE TRIGGER anonymous_responses_anonymous_only BEFORE INSERT OR UPDATE ON anonymous_responses
FOR EACH ROW EXECUTE FUNCTION check_response_anonymity('ANONYMOUS');
"""


def set_roles(roles: tuple[str, ...], schoolless: str) -> None:
    table = "school_memberships"
    role = op.f("ck_school_memberships_role")
    school = op.f("ck_school_memberships_school_matches_role")
    op.drop_constraint(role, table)
    op.drop_constraint(school, table)
    op.create_check_constraint(role, table, sa.column("role").in_(roles))
    op.create_check_constraint(school, table, f"(role {schoolless}) = (school_id IS NULL)")


def upgrade() -> None:
    set_roles(NEW_ROLES, "IN ('GORONO_ADMIN', 'DEVELOPMENT_SPECIALIST')")
    op.create_table(
        "survey_assignments",
        sa.Column("survey_version_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "PAUSED",
                "CLOSED",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_attempts", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "due_at > opens_at", name=op.f("ck_survey_assignments_due_after_opening")
        ),
        sa.CheckConstraint(
            "max_attempts > 0", name=op.f("ck_survey_assignments_max_attempts_positive")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_survey_assignments_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["survey_version_id"],
            ["survey_versions.id"],
            name=op.f("fk_survey_assignments_survey_version_id_survey_versions"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_survey_assignments")),
    )
    op.create_index(
        "ix_survey_assignments_status_due_at",
        "survey_assignments",
        ["status", "due_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_survey_assignments_survey_version_id"),
        "survey_assignments",
        ["survey_version_id"],
        unique=False,
    )
    op.create_table(
        "anonymous_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["survey_assignments.id"],
            name=op.f("fk_anonymous_responses_assignment_id_survey_assignments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_anonymous_responses")),
    )
    op.create_index(
        op.f("ix_anonymous_responses_assignment_id"),
        "anonymous_responses",
        ["assignment_id"],
        unique=False,
    )
    op.create_table(
        "assignment_recipients",
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("school_id", sa.Uuid(), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "GORONO_ADMIN",
                "SCHOOL_DIRECTOR",
                "SCHOOL_DEPUTY",
                "TEACHER",
                "SCHOOL_ORGANIZER",
                "DEVELOPMENT_SPECIALIST",
                name="role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("attempts_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["survey_assignments.id"],
            name=op.f("fk_assignment_recipients_assignment_id_survey_assignments"),
        ),
        sa.ForeignKeyConstraint(
            ["school_id"], ["schools.id"], name=op.f("fk_assignment_recipients_school_id_schools")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_assignment_recipients_user_id_users")
        ),
        sa.PrimaryKeyConstraint("assignment_id", "user_id", name=op.f("pk_assignment_recipients")),
    )
    op.create_index(
        op.f("ix_assignment_recipients_user_id"), "assignment_recipients", ["user_id"], unique=False
    )
    op.create_table(
        "assignment_targets",
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("school_id", sa.Uuid(), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "GORONO_ADMIN",
                "SCHOOL_DIRECTOR",
                "SCHOOL_DEPUTY",
                "TEACHER",
                "SCHOOL_ORGANIZER",
                "DEVELOPMENT_SPECIALIST",
                name="role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "num_nonnulls(school_id, role, user_id) = 1",
            name=op.f("ck_assignment_targets_exactly_one"),
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["survey_assignments.id"],
            name=op.f("fk_assignment_targets_assignment_id_survey_assignments"),
        ),
        sa.ForeignKeyConstraint(
            ["school_id"], ["schools.id"], name=op.f("fk_assignment_targets_school_id_schools")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_assignment_targets_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assignment_targets")),
    )
    op.create_index(
        op.f("ix_assignment_targets_assignment_id"),
        "assignment_targets",
        ["assignment_id"],
        unique=False,
    )
    op.create_table(
        "responses",
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id", "user_id"],
            ["assignment_recipients.assignment_id", "assignment_recipients.user_id"],
            name="fk_responses_recipient",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_responses")),
        sa.UniqueConstraint(
            "assignment_id",
            "user_id",
            "attempt_number",
            name=op.f("uq_responses_assignment_id_user_id_attempt_number"),
        ),
    )
    op.execute(ANONYMITY)


def downgrade() -> None:
    op.drop_table("responses")
    op.drop_index(op.f("ix_assignment_targets_assignment_id"), table_name="assignment_targets")
    op.drop_table("assignment_targets")
    op.drop_index(op.f("ix_assignment_recipients_user_id"), table_name="assignment_recipients")
    op.drop_table("assignment_recipients")
    op.drop_index(op.f("ix_anonymous_responses_assignment_id"), table_name="anonymous_responses")
    op.drop_table("anonymous_responses")
    op.drop_index(op.f("ix_survey_assignments_survey_version_id"), table_name="survey_assignments")
    op.drop_index("ix_survey_assignments_status_due_at", table_name="survey_assignments")
    op.drop_table("survey_assignments")
    op.execute("DROP FUNCTION check_response_anonymity()")
    set_roles(OLD_ROLES, "= 'GORONO_ADMIN'")
