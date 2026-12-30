from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.database import get_engine
from app.models import AnonymousResponse, SurveyResponse
from app.schemas.survey import SurveyContent
from app.services.option_order import arranged, order_for
from tests.conftest import ALEMBIC
from tests.test_assignments import MINE, assign, publish
from tests.test_marking import ids, scores
from tests.test_results import RESULTS, close, get, submit, teachers
from tests.test_surveys import Json, content, question
from tests.world import World


def shuffled(*questions: Json) -> Json:
    return content(*questions) | {"shuffle_options": True}


def order(body: Json, number: int = 0) -> list[str]:
    return ids(body["content"]["sections"][0]["questions"][number])


def test_order_is_stable_and_differs_between_people_and_attempts() -> None:
    item, fixed, free = question("SINGLE_CHOICE", 5), question("DROPDOWN", 5), question()
    fixed["keep_order"] = True
    body = SurveyContent.model_validate(shuffled(item, fixed, free))
    assignment, people = uuid4(), [uuid4() for _ in range(40)]

    def seen(user: UUID, attempt: int = 1) -> tuple[str, ...]:
        found = order_for(body, assignment, user, attempt)
        assert list(found) == [item["id"]]
        assert sorted(found[item["id"]]) == sorted(ids(item))
        return tuple(found[item["id"]])

    assert [seen(user) for user in people] == [seen(user) for user in people]
    assert len({seen(user) for user in people}) > 10
    assert len({seen(people[0], attempt) for attempt in range(1, 20)}) > 5
    # Every option comes first for somebody.
    assert {seen(uuid4())[0] for _ in range(200)} == set(ids(item))

    plain = SurveyContent.model_validate(content(item))
    assert order_for(plain, assignment, people[0], 1) == {}
    assert arranged(plain, {}) == plain


@pytest.mark.integration
def test_each_attempt_keeps_the_order_it_was_answered_in(world: World) -> None:
    admin = world.admin(answers=True)
    names = [f"t{n}" for n in range(1, 7)]
    teachers(world, world.school(), *names)
    item, many = question("SINGLE_CHOICE", 6), question("MULTIPLE_CHOICE", 6)
    body = shuffled(item, many)
    given = assign(
        admin,
        publish(admin, body, marking=scores(item)),
        roles=["TEACHER"],
        max_attempts=None,
    )
    path = f"{MINE}/{given['id']}"
    seen: dict[str, list[str]] = {}
    for name in names:
        client = world.login(f"{name}@example.org")
        first = order(client.get(path).json())
        seen[name] = first
        assert order(client.get(path).json()) == first
        draft = {"attempt": 1, "answers": {item["id"]: ids(item)[5]}}
        assert client.put(f"{path}/draft", json=draft).status_code == 204
        assert order(client.get(path).json()) == first
        # Chosen in the order of the screen, stored in the order of the survey.
        chosen = {item["id"]: ids(item)[5], many["id"]: order(client.get(path).json(), 1)}
        submit(world, name, given, chosen)
        sent = client.get(f"{path}/responses/1").json()
        assert order(sent) == first
        assert sent["answers"][many["id"]] == ids(many)
    assert len({tuple(found) for found in seen.values()}) > 1

    # The next attempt has another order, the earlier one stays as it was.
    client = world.login("t1@example.org")
    assert order(client.get(path).json()) != seen["t1"]
    assert order(client.get(f"{path}/responses/1").json()) == seen["t1"]

    found = get(admin, given)
    assert found["average"]["percent"] == 100.0  # whatever the place of the best option
    assert [option["id"] for option in found["questions"][0]["options"]] == ids(item)
    rows = admin.get(f"{RESULTS}/{given['id']}/answers", params={"limit": 50}).json()["items"]
    stored = {row.id: row for row in world.session.scalars(select(SurveyResponse))}
    for row in rows:
        shown = admin.get(f"{RESULTS}/{given['id']}/answers/{row['id']}").json()
        assert order(shown) == stored[UUID(row["id"])].option_order[item["id"]]
        assert order(shown) in seen.values()

    get_engine().dispose()
    with pytest.raises(DBAPIError, match="downgrade would lose"):
        command.downgrade(ALEMBIC, "0022")


@pytest.mark.integration
def test_an_anonymous_answer_keeps_no_trace_of_the_order(world: World) -> None:
    admin = world.admin(answers=True)
    names = [f"t{n}" for n in range(1, 6)]
    teachers(world, world.school(), *names)
    many = question("MULTIPLE_CHOICE", 6)
    id_ = publish(admin, shuffled(many), anonymity_mode="ANONYMOUS")
    given = assign(admin, id_, roles=["TEACHER"])
    for name in names:
        client = world.login(f"{name}@example.org")
        first = order(client.get(f"{MINE}/{given['id']}").json())
        assert order(client.get(f"{MINE}/{given['id']}").json()) == first
        submit(world, name, given, {many["id"]: first})
    # The same for everybody, although each chose in another order.
    stored = world.session.scalars(select(AnonymousResponse.answers)).all()
    assert stored == [{many["id"]: ids(many)}] * 5
    assert {c.name for c in AnonymousResponse.__table__.columns} == {
        "id",
        "assignment_id",
        "answers",
    }
    close(admin, given)
    assert [o["count"] for o in get(admin, given)["questions"][0]["options"]] == [5] * 6


@pytest.mark.integration
def test_surveys_without_shuffling_store_nothing(world: World) -> None:
    admin = world.admin()
    teachers(world, world.school(), "t1")
    item = question("SINGLE_CHOICE", 6)
    given = assign(admin, publish(admin, content(item)), roles=["TEACHER"])
    client = world.login("t1@example.org")
    assert order(client.get(f"{MINE}/{given['id']}").json()) == ids(item)
    submit(world, "t1", given, {item["id"]: ids(item)[0]})
    assert world.session.execute(text("SELECT option_order FROM responses")).scalar_one() == {}
