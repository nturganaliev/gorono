"""oblast, districts and villages, and where each school is

Villages of Naryn oblast that have a school, as the Ministry of Education spells them in
Russian. The Kyrgyz spelling is ours and has to be checked by a native speaker.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-29 05:00:00+00:00
"""

from uuid import UUID, uuid5

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | None = None
depends_on: str | None = None

NAMESPACE = UUID("6f1d2f0e-3f0c-4a53-9d0b-0b9a1c7e4a10")
OBLAST = "Нарынская область=Нарын облусу"
# "Russian=Kyrgyz", or one word where both are the same.
DISTRICTS = {
    "город Нарын=Нарын шаары": "",
    "Ак-Талинский район=Ак-Талаа району": """
        Ак-Кыя; Ак-Тал; Ак-Чий; Баетово=Баетов; Байгенчек=Байгөнчөк; Джаны-Талап=Жаңы-Талап;
        Джаны-Тилек=Жаңы-Тилек; Жерге-Тал; Кадыралы; Каиынды-Булак=Кайыңды-Булак;
        Кара-Бюрген=Кара-Бүргөн; Кара-Ой; Конорчок=Коңорчок; Кош-Дебе=Кош-Дөбө; Терек;
        Угют=Үгүт; Чолок-Кайын=Чолок-Кайың
    """,
    "Ат-Башинский район=Ат-Башы району": """
        Ак-Джар=Ак-Жар; Ак-Моюн; Ак-Муз; Ат-Башы; Ача-Каинды=Ача-Кайыңды;
        Баш-Каинды=Баш-Кайыңды; Бирдик; Большевик; Джаны-Кюч=Жаңы-Күч; Дыйкан;
        Им. Калинина=Калинин атындагы айыл; Казыбек; Кара-Булун=Кара-Булуң; Кара-Суу;
        Кызыл-Туу; Озгерюш=Өзгөрүш; Первомайское; Талды-Суу; Терек-Суу
    """,
    "Жумгальский район=Жумгал району": """
        Ак-Татыр; Арал; Базар-Турук; Байзак; Баш-Кууганды; Беш-Терек; Джумгал=Жумгал;
        Кара-Булак; Кок-Ой=Көк-Ой; Котур-Суу; Кызарт; Кызыл-Жылдыз; Кызыл-Эмгек; Лама;
        Мин-Куш=Миң-Куш; Табылгыты; Таш-Добо=Таш-Дөбө; Тюгель-Сай=Түгөл-Сай; Чаек;
        Чон-Добо=Чоң-Дөбө; Эпкин
    """,
    "Кочкорский район=Кочкор району": """
        Ак-Джар=Ак-Жар; Ак-Кыя; Ак-Талаа; Ак-Чий; Ара-Кель=Ара-Көл; Арсы;
        Большевик (Б.Исакеев)=Б. Исакеев; Бугучу; Ден-Алыш=Дөң-Алыш; Джаны-Джол=Жаңы-Жол;
        Кара-Кюнгей=Кара-Күңгөй; Кара-Мойнок; Кара-Саз; Кара-Суу; Кара-Тоо;
        Кок-Джар=Көк-Жар; Комсомол; Кочкорка=Кочкор; Кум-Дебе=Кум-Дөбө;
        Кызыл-Дебе=Кызыл-Дөбө; Мантыш; Оро-Башы; Орток; Осовиахим; Сары-Булак;
        Семиз-Бель=Семиз-Бел; Телек=Төлөк; Туз; Чекилдек; Чолпон; Шамшы; Эпкин
    """,
    "Нарынский район=Нарын району": """
        Ак-Кудук; Ак-Кыя; Ак-Талаа; Алыш; Восьмое-Марта=8-Март; Дебелюу=Дөбөлүү;
        Джалгыз-Терек=Жалгыз-Терек; Джан-Булак=Жан-Булак; Джер-Кечкю=Жер-Көчкү;
        Джергетал=Жерге-Тал; Достук; Жылан-Арык; Ийри-Суу;
        Им. Куйбышева=Куйбышев атындагы айыл; Казан-Куйган; Кайынды=Кайыңды; Кенеш=Кеңеш;
        Куланак; Кызыл-Джылдыз (Кара-Чий)=Кызыл-Жылдыз (Кара-Чий); Лакол;
        Мин-Булак=Миң-Булак; Орнок=Өрнөк; Орто-Нура; Орто-Саз; Орюк-Там=Өрүк-Там;
        Таш-Башат; Учкун; Шоро; Эки-Нарын; Эмгек-Талаа; Эмгекчил; Эчки-Башы
    """,
}


def upgrade() -> None:
    places = op.create_table(
        "places",
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("name_ru", sa.String(100), nullable=False),
        sa.Column("name_ky", sa.String(100), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["places.id"], name=op.f("fk_places_parent_id_places")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_places")),
        sa.UniqueConstraint("parent_id", "name_ru", name=op.f("uq_places_parent_id_name_ru")),
    )
    rows: list[dict[str, object]] = []

    def add(names: str, parent: UUID | None) -> UUID:
        ru, _, ky = names.partition("=")
        place = uuid5(parent or NAMESPACE, ru)
        rows.append({"id": place, "parent_id": parent, "name_ru": ru, "name_ky": ky or ru})
        return place

    oblast = add(OBLAST, None)
    for names, villages in DISTRICTS.items():
        district = add(names, oblast)
        for village in " ".join(villages.split()).split("; "):
            if village:
                add(village, district)
    op.bulk_insert(places, rows)

    op.add_column("schools", sa.Column("place_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_schools_place_id_places"), "schools", "places", ["place_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_schools_place_id_places"), "schools", type_="foreignkey")
    op.drop_column("schools", "place_id")
    op.drop_table("places")
