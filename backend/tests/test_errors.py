import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.main import create_app

SECRET = "do-not-leak"  # noqa: S105


class Payload(BaseModel):
    age: int


@pytest.fixture
def client() -> TestClient:
    app = create_app()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError(SECRET)

    @app.post("/validate")
    def validate(payload: Payload) -> None: ...

    return TestClient(app)


def test_not_found_uses_uniform_format(client: TestClient) -> None:
    response = client.get("/api/v1/missing")
    body = response.json()
    assert response.status_code == 404
    assert set(body) == {"code", "message", "details", "request_id"}
    assert body["code"] == "not_found"
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_validation_error_does_not_echo_input(client: TestClient) -> None:
    response = client.post("/validate", json={"age": SECRET})
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert response.json()["details"][0]["loc"] == ["body", "age"]
    assert SECRET not in response.text


def test_unexpected_error_leaks_nothing(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        response = client.get("/boom", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert SECRET not in response.text
    assert SECRET not in caplog.text
    assert response.json()["request_id"] in caplog.text


def test_cors_rejects_other_origins(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_api_docs_are_off_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_BASE_URL", "https://gorono.test")
    monkeypatch.setenv("SMTP_FROM", "noreply@gorono.test")
    client = TestClient(create_app())
    assert client.get("/api/v1/docs").status_code == 404
    assert client.get("/api/v1/openapi.json").status_code == 404


def test_access_log_has_no_query_string(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.access"):
        client.get("/api/v1/health/live", params={"q": SECRET})
    messages = [r.getMessage() for r in caplog.records if r.name == "app.access"]
    assert len(messages) == 1
    assert "/api/v1/health/live" in messages[0]
    assert SECRET not in messages[0]
