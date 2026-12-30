import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters


def now() -> datetime:
    return datetime.now(UTC)


def readable_password() -> str:
    """Easy to read aloud and retype: no look-alikes such as 0 and o, or 1 and l. 59 bits."""
    letters = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def hash_passwords(passwords: list[str]) -> list[str]:
    """Hashing is slow on purpose, so hundreds are done several at a time."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(hash_password, passwords))


@lru_cache
def _dummy_hash() -> str:
    return _hasher.hash(secrets.token_urlsafe())


def verify_password(password_hash: str | None, password: str) -> bool:
    """With no hash, do the same work so response time does not reveal unknown emails."""
    try:
        _hasher.verify(password_hash or _dummy_hash(), password)
    except VerificationError:
        return False
    return password_hash is not None


def new_token() -> tuple[str, str]:
    """Return (raw token for the client, hash for the database)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_access_token(session_id: UUID) -> str:
    settings = get_settings()
    issued = now()
    claims = {
        "sid": str(session_id),
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")


def read_access_token(token: str) -> UUID | None:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "sid"]},
        )
        return UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, AttributeError):
        return None
