import pytest

from tests.world import API, World


def test_administrators_change_the_words_of_the_site(world: World) -> None:
    admin, visitor = world.admin(), world.client()
    data = {"key": "Nav.login", "ru": "Вход", "ky": None}
    assert admin.put(f"{API}/admin/texts", json=data).json()["changed"]["ru"] == {
        "Nav.login": "Вход"
    }
    assert visitor.get(f"{API}/texts?locale=ru").json() == {"Nav.login": "Вход"}
    assert visitor.get(f"{API}/texts?locale=ky").json() == {}
    event = world.audit()[-1]
    assert event.action == "site.text_changed"
    assert event.details == {"key": "Nav.login", "languages": ["ru"]}

    # Saving the same again changes nothing.
    admin.put(f"{API}/admin/texts", json=data)
    assert len(world.audit()) == 1

    admin.put(f"{API}/admin/texts", json=data | {"ru": None})
    assert visitor.get(f"{API}/texts?locale=ru").json() == {}


def test_a_letter_is_sent_with_the_changed_words(world: World) -> None:
    admin, school = world.admin(), world.school()
    key = "Mail.VERIFY_EMAIL"
    for part, text in (("subject", "Привет"), ("body", "Ссылка: {link}, {hours} часов")):
        data = {"key": f"{key}.{part}", "ru": text, "ky": None}
        assert admin.put(f"{API}/admin/texts", json=data).status_code == 200
    world.register(school)
    message = world.deliver()
    assert message["Subject"] == "Привет"
    assert message.get_content().startswith("Ссылка: http")
    # The letters are not for everybody.
    assert world.client().get(f"{API}/texts?locale=ru").json() == {}


@pytest.mark.parametrize(
    ("key", "text"),
    [
        ("Mail.VERIFY_EMAIL.body", "Без ссылки"),
        ("Mail.VERIFY_EMAIL.body", "{link} {hours} {other}"),
        ("Mail.VERIFY_EMAIL.body", "{link.__class__} {link} {hours}"),
        ("Mail.VERIFY_EMAIL.body", "{link:>999999} {hours}"),
        ("Mail.VERIFY_EMAIL.body", "{link} {hours"),
        ("Mail.VERIFY_EMAIL.subject", "Две\nстроки"),
        ("Nav.login", ""),
        ("Nav.login\n", "Вход"),
        ("login", "Вход"),
    ],
)
def test_a_text_that_would_break_the_site_is_refused(world: World, key: str, text: str) -> None:
    response = world.admin().put(f"{API}/admin/texts", json={"key": key, "ru": text, "ky": None})
    assert response.status_code == 422
    assert world.audit() == []
