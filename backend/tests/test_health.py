import pytest
from fastapi.testclient import TestClient

from app.schemas.health import CheckStatus
from app.services.health import HealthService


def test_live_does_not_need_dependencies(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("database", "redis", "status"),
    [("ok", "ok", 200), ("unavailable", "ok", 503), ("ok", "unavailable", 503)],
)
def test_ready_needs_every_dependency(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    database: CheckStatus,
    redis: CheckStatus,
    status: int,
) -> None:
    monkeypatch.setattr(HealthService, "check_database", lambda self: database)
    monkeypatch.setattr(HealthService, "check_redis", lambda self: redis)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == status
    assert response.json()["checks"] == {"database": database, "redis": redis}


def test_ready_reports_outage_without_leaking_connection_details(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "unavailable", "redis": "unavailable"},
    }
