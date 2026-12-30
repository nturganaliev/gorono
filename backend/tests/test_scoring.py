import io

import pytest
from openpyxl import load_workbook

from app.schemas.survey import Marking, SurveyContent
from app.services.scoring import Scoring
from tests.test_assignments import MINE, assign, publish
from tests.test_marking import ids, scores
from tests.test_question_import import FILE, HEAD, draft
from tests.test_results import RESULTS, close, export, get, rows, submit, teachers
from tests.test_staff_import import excel
from tests.test_surveys import SURVEYS, Json, content, question
from tests.world import World


def scoring(*pairs: tuple[Json, list[int]]) -> Scoring:
    points = {i: n for item, given in pairs for i, n in zip(ids(item), given, strict=True)}
    body = SurveyContent.model_validate(content(*(item for item, _ in pairs), question()))
    return Scoring(body, Marking.model_validate({"points": points}))


def test_points_belong_to_the_option_and_not_to_its_place() -> None:
    item = question("SINGLE_CHOICE", 4)
    found = scoring((item, [3, 0, 1, 2]))
    assert [found.of({item["id"]: id_}).points for id_ in ids(item)] == [3, 0, 1, 2]
    first = ids(item)[0]
    item["options"].reverse()
    assert scoring((item, [2, 1, 0, 3])).of({item["id"]: first}).points == 3


def test_questions_left_out_do_not_lower_the_result() -> None:
    one, two = question("SINGLE_CHOICE", 4), question("DROPDOWN", 3)
    found = scoring((one, [0, 1, 2, 3]), (two, [0, 5, 10]))
    both = found.of({one["id"]: ids(one)[2], two["id"]: ids(two)[1]})
    assert (both.points, both.maximum, both.percent) == (7, 13, 53.8)
    only = found.of({one["id"]: ids(one)[2]})
    assert (only.points, only.maximum, only.percent) == (2, 3, 66.7)
    nothing = found.of({})
    assert (nothing.points, nothing.maximum, nothing.percent) == (0, 0, None)

    average = found.average([{one["id"]: ids(one)[3]}, {two["id"]: ids(two)[0]}, {}])
    assert average is not None  # who answered nothing with points is not counted as zero
    assert (average.responses, average.points, average.maximum) == (2, 1.5, 6.5)
    assert average.percent == 50.0
    assert found.average([]) is None
    # A maximum of zero has no percentage.
    assert scoring((one, [0, 0, 0, 0])).of({one["id"]: ids(one)[0]}).percent is None


@pytest.mark.integration
def test_scores_of_people_need_the_permission(world: World) -> None:
    admin, plain = world.admin(answers=True), world.admin("plain@example.org")
    names = ["t1", "t2", "t3", "t4", "t5"]
    teachers(world, world.school(), *names)
    item, free = question("SINGLE_CHOICE", 4), question() | {"required": False}
    given = assign(
        admin, publish(admin, content(item, free), marking=scores(item)), roles=["TEACHER"]
    )
    for name, chosen in zip(names, (0, 1, 2, 3, 3), strict=True):
        submit(world, name, given, {item["id"]: ids(item)[chosen]})

    found = get(admin, given)
    assert found["average"] == {"responses": 5, "points": 1.8, "maximum": 3.0, "percent": 60.0}
    asked, written = found["questions"]
    assert [option["points"] for option in asked["options"]] == [0, 1, 2, 3]
    assert (asked["average_points"], asked["maximum_points"]) == (1.8, 3)
    assert (written["average_points"], written["maximum_points"]) == (None, None)

    path = f"{RESULTS}/{given['id']}/answers"
    listed = admin.get(path).json()["items"]
    assert sorted(row["score"]["points"] for row in listed) == [0, 1, 2, 3, 3]
    one = admin.get(f"{path}/{listed[0]['id']}").json()
    assert one["score"] == listed[0]["score"]
    assert "results.scores_viewed" in [event.action for event in world.audit()]

    table = rows(export(admin, given, "answers", "csv").content)
    assert table[0][-3:] == ["Баллы", "Максимум", "Результат, %"]
    assert [row[-3:] for row in table[1:4]] == [
        ["0", "3", "0,0"],
        ["1", "3", "33,3"],
        ["2", "3", "66,7"],
    ]
    table = rows(export(admin, given, "summary", "csv").content)
    assert table[0][5:] == ["Баллы", "Средний балл", "Максимум"]
    assert table[1][5:] == ["0", "1,8", "3"]
    assert table[-1][1:4] == ["Средний результат, %", "", "60,0"]
    book = load_workbook(io.BytesIO(export(admin, given, "answers", "xlsx").content))
    assert [cell.value for cell in book.active[3]][-3:] == [1, 3, 33.3]

    # Without the permission: nothing before the survey is closed, then the average alone.
    assert get(plain, given)["average"] is None
    assert plain.get(path).status_code == 403
    close(admin, given)
    assert get(plain, given)["average"]["percent"] == 60.0
    assert plain.get(f"{path}/{listed[0]['id']}").status_code == 403


@pytest.mark.integration
def test_an_anonymous_survey_shows_only_the_average(world: World) -> None:
    admin = world.admin(answers=True)
    names = ["t1", "t2", "t3", "t4", "t5"]
    teachers(world, world.school(), *names)
    item = question("SINGLE_CHOICE", 2)
    id_ = publish(admin, content(item), marking=scores(item), anonymity_mode="ANONYMOUS")
    few, enough = (assign(admin, id_, roles=["TEACHER"]) for _ in range(2))
    for given, people in ((few, names[:4]), (enough, names)):
        for name in people:
            submit(world, name, given, {item["id"]: ids(item)[name == "t1"]})
    assert get(admin, enough)["average"] is None
    close(admin, few)
    close(admin, enough)
    assert (get(admin, few)["hidden"], get(admin, few)["average"]) == ("TOO_FEW", None)
    assert get(admin, enough)["average"]["percent"] == 20.0
    assert admin.get(f"{RESULTS}/{enough['id']}/answers").status_code == 403


@pytest.mark.integration
def test_points_added_later_do_not_touch_what_was_answered(world: World) -> None:
    admin = world.admin(answers=True)
    teachers(world, world.school(), "t1")
    item = question("SINGLE_CHOICE", 2)
    body = content(item)
    id_ = publish(admin, body)
    given = assign(admin, id_, roles=["TEACHER"])
    submit(world, "t1", given, {item["id"]: ids(item)[1]})
    survey = admin.get(f"{SURVEYS}/{id_}").json()
    keys = ("code", "kind", "anonymity_mode", "content", "revision")
    data = {key: survey[key] for key in keys} | {"marking": scores(item)}
    assert admin.put(f"{SURVEYS}/{id_}", json=data).is_success
    assert admin.post(f"{SURVEYS}/{id_}/publish", json={"revision": 2}).is_success
    found = get(admin, given)
    assert (found["average"], found["questions"][0]["options"][1]["points"]) == (None, None)
    [row] = admin.get(f"{RESULTS}/{given['id']}/answers").json()["items"]
    assert row["score"] is None
    assert rows(export(admin, given, "answers", "csv").content)[0][-1] != "Результат, %"
    mine = world.login("t1@example.org").get(f"{MINE}/{given['id']}")
    assert "points" not in mine.text


@pytest.mark.integration
def test_points_come_with_the_file_unless_switched_off(world: World) -> None:
    admin = world.admin()
    data = excel(HEAD, ["Часто?", "никогда", "редко", "часто", "всегда"], ["Да?", "нет", "да"])
    for with_points, expected in ((True, [[0, 1, 2, 3], [0, 1]]), (False, [[], []])):
        to = draft(admin)
        path = f"{SURVEYS}/{to['id']}/questions"
        params: dict[str, str | bool | int] = {"with_points": with_points}
        checked = admin.post(f"{path}/check", content=data, headers=FILE, params=params).json()
        assert [row["points"] for row in checked["rows"]] == expected
        params |= {"digest": checked["digest"], "revision": 1}
        # What was shown with points cannot be added without them.
        other = params | {"with_points": not with_points}
        refused = admin.post(f"{path}/import", content=data, headers=FILE, params=other)
        assert refused.json()["code"] == "file_changed"
        done = admin.post(f"{path}/import", content=data, headers=FILE, params=params).json()
        added = done["survey"]["content"]["sections"][0]["questions"]
        points = done["survey"]["marking"]["points"]
        assert [[points[i] for i in ids(q) if i in points] for q in added] == expected
        assert done["survey"]["problems"] == []
