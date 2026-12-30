import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

# Unit tests never connect; port 1 makes an accidental connection fail at once.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "postgresql+psycopg://unused:unused@127.0.0.1:1/unused"
os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"
os.environ["JWT_SECRET"] = "test-only-secret-" + "x" * 32
os.environ["APP_BASE_URL"] = "http://localhost:3000"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_engine
from app.core.rate_limit import get_redis
from app.main import create_app
from app.models import Base
from tests.world import World

ALEMBIC = Config(Path(__file__).parents[1] / "alembic.ini")


def clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_redis.cache_clear()


@pytest.fixture(autouse=True)
def fresh_settings() -> Iterator[None]:
    clear_caches()
    yield
    clear_caches()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def empty_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    with temporary_database() as url:
        monkeypatch.setenv("DATABASE_URL", url)
        monkeypatch.setenv("REDIS_URL", os.environ["TEST_REDIS_URL"])
        yield url
        get_engine().dispose()


class temporary_database:
    """Creates and drops its own database, so development data is never touched."""

    def __enter__(self) -> str:
        admin_url = make_url(os.environ["TEST_DATABASE_URL"])
        self.name = f"gorono_test_{uuid4().hex}"
        self.admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
        with self.admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{self.name}"'))
        return admin_url.set(database=self.name).render_as_string(hide_password=False)

    def __exit__(self, *_: object) -> None:
        with self.admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{self.name}" WITH (FORCE)'))
        self.admin.dispose()


@pytest.fixture(scope="session")
def migrated_url() -> Iterator[str]:
    with temporary_database() as url:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("DATABASE_URL", url)
            clear_caches()
            command.upgrade(ALEMBIC, "head")
        clear_caches()
        yield url


@pytest.fixture
def world(migrated_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    """A clean migrated database plus helpers to sign people up and in."""
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    monkeypatch.setenv("REDIS_URL", os.environ["TEST_REDIS_URL"])
    clear_caches()
    engine = get_engine()
    with engine.begin() as connection:
        tables = ", ".join(
            table.name
            for table in Base.metadata.sorted_tables
            if table.name not in ("places", "school_locations", "survey_categories")
        )
        # These come with the migrations.
        connection.execute(text(f"TRUNCATE {tables}"))
    redis = get_redis()
    for key in redis.scan_iter("ratelimit:test:*"):
        redis.delete(key)
    with Session(engine) as session:
        yield World(session, monkeypatch)
    engine.dispose()
