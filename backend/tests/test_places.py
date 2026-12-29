import io

import pytest
from openpyxl import Workbook

from app.core.errors import AppError
from app.models import Place, School
from app.services import school_import
from app.services.school_import import COLUMNS, plain_ky, plain_ru, street
from tests.world import API, World


def test_names_lose_the_legal_wrapping() -> None:
    assert plain_ru("Учреждение “Школа имени Асана”") == "Школа имени Асана"
    assert plain_ru("Учреждение Школа имени Асана”") == "Школа имени Асана"
    assert plain_ru("Учреждение “Организация “Уя”") == "Организация “Уя”"
    assert plain_ru("Общественный фонд “Билимкана”") == "Общественный фонд “Билимкана”"
    assert plain_ru("Средняя общеобразовательная школа") == "Средняя общеобразовательная школа"
    school = "Общеобразовательная школа"
    assert plain_ru("Учреждение ” Общеобразовательная школа”") == school
    assert plain_ru("Учреждение “Обшеобразовательная школа”") == school
    assert plain_ru("Учреждение “ОБщеобразавательная школа”") == school
    assert plain_ky("“Асан атындагы мектеби” мекемеси") == "Асан атындагы мектеби"
    assert plain_ky("Асан атындагы мектеби” мекемеси") == "Асан атындагы мектеби"
    assert plain_ky("“Уя” билим берүү уюму” мекемеси") == "“Уя” билим берүү уюму"
    assert plain_ky("«Сапат» мекемесинин филиалы") == "«Сапат» мекемесинин филиалы"
    assert street("Нарынская обл.,Кочкорский р-н,с. Туз, улица Мира, 1") == "улица Мира, 1"
    assert street("улица Мира, 1") == "улица Мира, 1"


def excel(*schools: tuple[str, str, str, str]) -> bytes:
    book = Workbook()
    sheet = book.create_sheet("Schools")
    sheet.append(list(COLUMNS.values()))
    for oblast, district, village, code in schools:
        sheet.append([oblast, district, village, f"Школа {code}", f"Мектеп {code}", "", code])
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()


@pytest.mark.integration
def test_schools_are_loaded_once_with_their_places(world: World) -> None:
    world.school("1")
    data = excel(
        ("Naryn", "Kochkor district", "Кок-Джар", "1"),
        ("Naryn", "Kochkor district", "Кок-Джар", "2"),
        ("Naryn", "Naryn city", "Нарын", "3"),
        ("Naryn", "Naryn district", "Нет такого", "4"),
        ("Talas", "Talas district", "Талас", "5"),
    )
    loaded = school_import.load(world.session, data)
    assert (loaded.added, loaded.known) == (3, 1)
    assert loaded.unknown_villages == ["Нарынский район: Нет такого"]
    assert school_import.load(world.session, data).added == 0

    client = world.client()
    places = {place["id"]: place for place in client.get(f"{API}/places").json()}
    schools = {s["name_ru"]: s["place_id"] for s in client.get(f"{API}/schools").json()}
    assert schools["Школа 1"] is None
    village = places[schools["Школа 2"]]
    assert (village["name_ru"], village["name_ky"]) == ("Кок-Джар", "Көк-Жар")
    district = places[village["parent_id"]]
    assert district["name_ru"] == "Кочкорский район"
    assert places[district["parent_id"]]["name_ru"] == "Нарынская область"
    assert places[schools["Школа 3"]]["name_ru"] == "город Нарын"
    assert places[schools["Школа 4"]]["name_ru"] == "Нарынский район"

    with pytest.raises(AppError):
        school_import.load(world.session, b"not excel")


@pytest.mark.integration
def test_a_school_gets_a_place_from_the_list(world: World) -> None:
    admin = world.admin()
    place = world.session.query(Place).filter_by(name_ru="Кочкорка").one()
    data = {"code": "7", "name_ru": "Школа 7", "name_ky": "Мектеп 7", "place_id": str(place.id)}
    school = admin.post(f"{API}/admin/schools", json=data).json()
    assert school["place_id"] == str(place.id)
    wrong = data | {"code": "8", "place_id": school["id"]}
    answer = admin.post(f"{API}/admin/schools", json=wrong)
    assert (answer.status_code, answer.json()["code"]) == (422, "place_unknown")
    path = f"{API}/admin/schools/{school['id']}"
    assert admin.put(path, json=wrong).status_code == 422
    assert admin.put(path, json=data | {"place_id": None}).json()["place_id"] is None
    assert world.session.query(School).count() == 1
