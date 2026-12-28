import os
import smtplib
import sys
from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app import cli
from app.core.config import Settings, get_settings
from app.core.rate_limit import get_redis
from app.core.security import now
from app.models import AuthSession, EmailDelivery, RefreshToken, UserToken
from app.models.enums import EmailStatus, EmailTemplate, Role, TokenPurpose
from app.services import mail, monitor
from tests.world import API, World

SAFE = {
    "APP_ENV": "production",
    "APP_BASE_URL": "https://gorono.test",
    "SMTP_FROM": "noreply@gorono.test",
}


@pytest.mark.parametrize(
    "unsafe",
    [
        {"APP_BASE_URL": "http://gorono.test"},
        {"APP_BASE_URL": "https://gorono.test/"},
        {"SMTP_USE_TLS": "false"},
        {"SMTP_FROM": "noreply@example.org"},
        {"HEARTBEAT_URL": "file:///etc/passwd"},
        {"JWT_SECRET": "short"},
        {"LAN_ORIGIN": "http://192.168.0.2:3000"},
    ],
)
def test_production_refuses_unsafe_settings(
    monkeypatch: pytest.MonkeyPatch, unsafe: dict[str, str]
) -> None:
    for name, value in SAFE.items():
        monkeypatch.setenv(name, value)
    Settings()
    for name, value in unsafe.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert "test-only-secret" not in str(error.value)
    assert "unused" not in str(error.value)


@pytest.mark.parametrize(("port", "steps"), [(465, ["ssl"]), (587, ["plain", "starttls"])])
def test_mail_is_always_encrypted(
    monkeypatch: pytest.MonkeyPatch, port: int, steps: list[str]
) -> None:
    done: list[str] = []
    sent: list[EmailMessage] = []

    class Server:
        def __init__(self, *_: object, context: object = None, timeout: int) -> None:
            done.append("ssl" if context else "plain")

        def __enter__(self) -> "Server":
            return self

        def __exit__(self, *_: object) -> None: ...

        def starttls(self, context: object) -> None:
            done.append("starttls")

        def send_message(self, message: EmailMessage) -> None:
            sent.append(message)

    monkeypatch.setattr(smtplib, "SMTP", Server)
    monkeypatch.setattr(smtplib, "SMTP_SSL", Server)
    monkeypatch.setenv("SMTP_PORT", str(port))
    monkeypatch.setenv("SMTP_FROM", "noreply@gorono.test")
    get_settings.cache_clear()
    mail.send_smtp(EmailMessage())
    assert done == steps
    assert sent[0]["Date"] and sent[0]["Message-ID"].endswith("@gorono.test>")


def delivery(world: World, hours: float, status: EmailStatus = EmailStatus.PENDING) -> str:
    user = world.user(f"{uuid4().hex}@example.org", Role.GORONO_ADMIN)
    row = EmailDelivery(
        user_id=user.id,
        template=EmailTemplate.RESET_PASSWORD,
        status=status,
        created_at=now() - timedelta(hours=hours),
    )
    world.session.add(row)
    world.session.commit()
    return str(row.id)


@pytest.mark.integration
@pytest.mark.parametrize(
    ("code", "status"), [(550, EmailStatus.REFUSED), (450, EmailStatus.FAILED)]
)
def test_a_refused_address_is_not_retried_or_logged(
    world: World, code: int, status: EmailStatus
) -> None:
    id_ = UUID(delivery(world, 2))

    def refuse(message: EmailMessage) -> None:
        raise smtplib.SMTPRecipientsRefused({message["To"]: (code, b"no such user")})

    if status == EmailStatus.FAILED:
        with pytest.raises(mail.MailError) as error:
            mail.deliver(world.session, id_, refuse)
        assert str(error.value) == "SMTPRecipientsRefused"
    else:
        mail.deliver(world.session, id_, refuse)
    assert world.session.get_one(EmailDelivery, id_).status == status
    assert monitor.stuck_emails(world.session) == ([id_] if code == 450 else [])


@pytest.mark.integration
def test_only_stuck_emails_are_tried_again(world: World) -> None:
    delivery(world, 0.5)
    delivery(world, 2, EmailStatus.SENT)
    delivery(world, 30)
    lost, failed = delivery(world, 3), delivery(world, 2, EmailStatus.FAILED)
    assert [str(id_) for id_ in monitor.stuck_emails(world.session)] == [lost, failed]


@pytest.mark.integration
def test_problems_are_reported_once_a_day_and_good_health_every_time(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("ALERT_EMAIL", "ops@gorono.test")
    monkeypatch.setenv("HEARTBEAT_URL", "https://heartbeat.test/x")
    get_settings.cache_clear()
    get_redis().delete("alerted:test")
    beats: list[str] = []

    class Answer:
        def __enter__(self) -> None: ...
        def __exit__(self, *_: object) -> None: ...

    def urlopen(url: str, timeout: int) -> Answer:
        beats.append(url)
        return Answer()

    monkeypatch.setattr(monitor, "urlopen", urlopen)
    monkeypatch.setattr(monitor, "DISK_LIMIT", 1)

    def refuse(_: EmailMessage) -> None:
        raise smtplib.SMTPServerDisconnected

    with pytest.raises(mail.MailError):
        monitor.watch(world.session, refuse)
    for _ in range(2):  # the refused alert did not count
        assert monitor.watch(world.session, world.inbox.append) == ["There is no good backup yet"]
    assert [m["To"] for m in world.inbox] == ["ops@gorono.test"]
    assert beats == []

    marker = tmp_path / "last-success"
    marker.touch()
    assert monitor.watch(world.session, world.inbox.append) == []
    assert beats == ["https://heartbeat.test/x"]

    old = (now() - timedelta(hours=27)).timestamp()
    os.utime(marker, (old, old))
    delivery(world, 2, EmailStatus.FAILED)
    [email, backup] = monitor.watch(world.session, world.inbox.append)
    assert (email, backup[:20]) == ("Emails that could not be sent: 1", "The last good backup")
    assert len(world.inbox) == 2

    monkeypatch.setattr(sys, "argv", ["cli", "status"])
    with pytest.raises(SystemExit, match="could not be sent: 1"):
        cli.main()


@pytest.mark.integration
def test_only_logins_that_ended_long_ago_are_purged(world: World) -> None:
    user = world.user("t@example.org", Role.GORONO_ADMIN)
    current = world.login("t@example.org")
    for days in (1, 8):
        ended = now() - timedelta(days=days)
        auth = AuthSession(user_id=user.id, expires_at=ended)
        world.session.add(auth)
        world.session.flush()
        world.session.add(RefreshToken(session_id=auth.id, token_hash=uuid4().hex))
        world.session.add(
            UserToken(
                user_id=user.id,
                purpose=TokenPurpose.RESET_PASSWORD,
                token_hash=uuid4().hex,
                expires_at=ended,
            )
        )
    world.session.commit()
    monitor.purge_expired_logins(world.session)
    counts = [
        world.session.scalar(select(func.count()).select_from(model))
        for model in (AuthSession, RefreshToken, UserToken)
    ]
    assert counts == [2, 2, 1]
    assert current.get(f"{API}/auth/me").status_code == 200


@pytest.mark.integration
@pytest.mark.parametrize(
    "change", ["UPDATE audit_events SET action = 'x'", "DELETE FROM audit_events"]
)
def test_the_audit_log_cannot_be_rewritten(world: World, change: str) -> None:
    world.register(world.school())
    assert world.audit()
    with pytest.raises(DBAPIError, match="cannot change"):
        world.session.execute(text(change))
