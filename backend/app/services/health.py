import logging

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.database import get_engine
from app.schemas.health import Checks, CheckStatus, Readiness

logger = logging.getLogger(__name__)


class HealthService:
    def readiness(self) -> Readiness:
        checks = Checks(database=self.check_database(), redis=self.check_redis())
        healthy = checks.database == "ok" and checks.redis == "ok"
        return Readiness(status="ok" if healthy else "unavailable", checks=checks)

    def check_database(self) -> CheckStatus:
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            logger.warning("Database check failed: %s", type(exc).__name__)
            return "unavailable"
        return "ok"

    def check_redis(self) -> CheckStatus:
        url = get_settings().redis_url.get_secret_value()
        try:
            with Redis.from_url(url, socket_connect_timeout=3, socket_timeout=3) as client:
                client.ping()
        except RedisError as exc:
            logger.warning("Redis check failed: %s", type(exc).__name__)
            return "unavailable"
        return "ok"
