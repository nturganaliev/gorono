"""categories of surveys, each with its own Excel table (ADR 0022)

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-31 09:00:00+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | None = None
depends_on: str | None = None

PLAIN = {
    "options": 4,
    "all_options": False,
    "points": [],
    "section": False,
    "required": False,
    "types": False,
}
SCORED = PLAIN | {"points": [0, 1, 2, 3]}
FIRST = [
    (
        "Общий опрос",
        "Жалпы сурамжылоо",
        "Узнать мнение. Вопросы с вариантами ответа, без баллов.",
        "Пикир билүү. Жооп варианттары бар суроолор, упайсыз.",
        PLAIN,
    ),
    (
        "Оценочный опрос",
        "Баалоо сурамжылоосу",
        "Оценить что-либо по одной шкале: в каждом вопросе четыре ответа, от 0 до 3 баллов.",
        "Бир нерсени бирдей шкала менен баалоо: ар бир суроодо төрт жооп, 0дөн 3 упайга чейин.",
        SCORED | {"all_options": True},
    ),
    (
        "Оценка учреждения",
        "Мекемени баалоо",
        "Условия и работа школы, по разделам и с баллами.",
        "Мектептин шарттары жана иши, бөлүмдөр боюнча жана упай менен.",
        SCORED | {"section": True},
    ),
    (
        "Оценка педагога",
        "Педагогду баалоо",
        "Работа педагога, по разделам и с баллами.",
        "Педагогдун иши, бөлүмдөр боюнча жана упай менен.",
        SCORED | {"section": True},
    ),
    (
        "Отзывы учеников",
        "Окуучулардын пикири",
        "Мнение учеников, по разделам. Часть вопросов можно сделать необязательными.",
        "Окуучулардын пикири, бөлүмдөр боюнча. Айрым суроолорду милдеттүү эмес кылса болот.",
        PLAIN | {"section": True, "required": True},
    ),
    (
        "Свой опрос",
        "Өз сурамжылоо",
        "Любые вопросы: с одним или несколькими ответами и с ответом словами.",
        "Каалаган суроолор: бир же бир нече жооптуу жана сөз менен жооп берилүүчү.",
        PLAIN | {"options": 6, "section": True, "required": True, "types": True},
    ),
]


def upgrade() -> None:
    categories = op.create_table(
        "survey_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name_ru", sa.String(200), nullable=False),
        sa.Column("name_ky", sa.String(200), nullable=False),
        sa.Column("description_ru", sa.String(500), nullable=False),
        sa.Column("description_ky", sa.String(500), nullable=False),
        sa.Column("template", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_survey_categories")),
        sa.UniqueConstraint("name_ru", name=op.f("uq_survey_categories_name_ru")),
        sa.UniqueConstraint("name_ky", name=op.f("uq_survey_categories_name_ky")),
    )
    for name_ru, name_ky, description_ru, description_ky, template in FIRST:
        op.execute(
            categories.insert().values(
                id=sa.func.gen_random_uuid(),
                name_ru=name_ru,
                name_ky=name_ky,
                description_ru=description_ru,
                description_ky=description_ky,
                template=template,
                is_active=True,
                # One after another, in this order: now() is the same for all of them.
                created_at=sa.func.clock_timestamp(),
            )
        )
    # The surveys there are stay without a category.
    op.add_column("surveys", sa.Column("category_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_surveys_category_id_survey_categories"),
        "surveys",
        "survey_categories",
        ["category_id"],
        ["id"],
    )
    op.create_index(op.f("ix_surveys_category_id"), "surveys", ["category_id"])
    op.create_check_constraint(
        "categories_only_surveys", "surveys", "assessment_type <> 'TEST' OR category_id IS NULL"
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM surveys WHERE category_id IS NOT NULL) THEN
                RAISE EXCEPTION 'there are surveys with a category that a downgrade would lose';
            END IF;
        END $$
        """
    )
    op.drop_column("surveys", "category_id")
    op.drop_table("survey_categories")
