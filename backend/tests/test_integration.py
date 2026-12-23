"""Real PostgreSQL and Redis. Set TEST_DATABASE_URL and TEST_REDIS_URL."""

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.database import get_engine
from tests.conftest import ALEMBIC

pytestmark = pytest.mark.integration


def test_ready_with_real_services(empty_database: str, client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_migrations_apply_match_models_and_reverse(empty_database: str) -> None:
    command.upgrade(ALEMBIC, "head")
    command.check(ALEMBIC)
    command.downgrade(ALEMBIC, "base")
    with get_engine().connect() as connection:
        assert inspect(connection).get_table_names() == ["alembic_version"]
        assert connection.scalar(text("SELECT count(*) FROM alembic_version")) == 0
    command.upgrade(ALEMBIC, "head")
