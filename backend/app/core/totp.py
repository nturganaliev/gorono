"""Codes from a phone app (RFC 6238): what every authenticator app supports."""

import base64
import hmac
import secrets
from urllib.parse import quote, urlencode

PERIOD = 30
ISSUER = "Gorono"


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.digest(base64.b32decode(secret), step.to_bytes(8), "sha1")
    offset = digest[-1] & 15
    number = int.from_bytes(digest[offset : offset + 4]) & 0x7FFFFFFF
    return f"{number % 1_000_000:06}"


def matching_step(secret: str, code: str, timestamp: float) -> int | None:
    """Accepts one step either way: phone clocks drift and people type slowly."""
    current = int(timestamp) // PERIOD
    for step in (current, current - 1, current + 1):
        if hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            return step
    return None


def app_link(secret: str, email: str) -> str:
    label = quote(f"{ISSUER}:{email}")
    return f"otpauth://totp/{label}?{urlencode({'secret': secret, 'issuer': ISSUER})}"
