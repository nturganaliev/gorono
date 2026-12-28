import re
from email.message import EmailMessage
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import totp
from app.core.security import hash_password, now
from app.main import create_app
from app.models import AuditEvent, School, SchoolMembership, User
from app.models.enums import Locale, MembershipStatus, Role, UserStatus
from app.services import mail

PASSWORD = "correct horse battery"  # noqa: S105
API = "/api/v1"
SECRET = totp.new_secret()


class World:
    def __init__(self, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
        self.session = session
        self.queued: list[UUID] = []
        self.inbox: list[EmailMessage] = []
        monkeypatch.setattr("app.services.accounts.enqueue_email", self.queued.append)
        monkeypatch.setattr(
            "app.services.administration.enqueue_email",
            lambda id_, bulk=False: self.queued.append(id_),
        )
        monkeypatch.setattr(
            "app.services.notifications.enqueue_email", lambda id_, bulk: self.queued.append(id_)
        )
        self.password_hash = hash_password(PASSWORD)

    def client(self) -> TestClient:
        """A separate browser: its own cookies."""
        return TestClient(create_app())

    def school(self, code: str = "s1", *, is_active: bool = True) -> School:
        school = School(code=code, name_ru=f"Школа {code}", name_ky=code, is_active=is_active)
        self.session.add(school)
        self.session.commit()
        return school

    def user(
        self,
        email: str,
        role: Role = Role.TEACHER,
        school: School | None = None,
        status: UserStatus = UserStatus.ACTIVE,
        *,
        second_step: bool = True,
    ) -> User:
        user = User(
            email=email,
            password_hash=self.password_hash,
            last_name="Иванова",
            first_name="Айгуль",
            preferred_locale=Locale.ru,
            status=status,
            email_verified_at=None if status == UserStatus.EMAIL_UNVERIFIED else now(),
            mfa_secret=SECRET if role == Role.GORONO_ADMIN and second_step else None,
        )
        self.session.add(user)
        self.session.flush()
        membership_status = {
            UserStatus.EMAIL_UNVERIFIED: MembershipStatus.PENDING,
            UserStatus.PENDING_APPROVAL: MembershipStatus.PENDING,
            UserStatus.REJECTED: MembershipStatus.REJECTED,
        }.get(status, MembershipStatus.ACTIVE)
        self.session.add(
            SchoolMembership(
                user_id=user.id,
                school_id=school.id if school else None,
                role=role,
                status=membership_status,
            )
        )
        self.session.commit()
        return user

    def code(self, email: str) -> str | None:
        """A code that works now, however many were used in this half-minute."""
        self.session.rollback()
        user = self.session.scalars(select(User).where(User.email == email)).one_or_none()
        if not user or not user.mfa_secret:
            return None
        user.mfa_last_step = 0
        self.session.commit()
        return totp.code_at(user.mfa_secret, int(now().timestamp()) // totp.PERIOD)

    def login(self, email: str, password: str = PASSWORD) -> TestClient:
        client = self.client()
        data = {"email": email, "password": password, "code": self.code(email)}
        response = client.post(f"{API}/auth/login", json=data)
        assert response.status_code == 200, response.text
        client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        return client

    def admin(self, email: str = "admin@example.org", *, answers: bool = False) -> TestClient:
        user = self.user(email, Role.GORONO_ADMIN)
        if answers:
            assert user.membership
            user.membership.can_view_answers = True
            self.session.commit()
        return self.login(email)

    def register(
        self, school: School | None, email: str = "new@example.org", **extra: str
    ) -> Response:
        data = {
            "email": email,
            "password": PASSWORD,
            "last_name": "Асанов",
            "first_name": "Бакыт",
            "school_id": str(school.id) if school else None,
            "role": "TEACHER",
            "locale": "ru",
        }
        return self.client().post(f"{API}/auth/register", json=data | extra)

    def deliver(self) -> EmailMessage:
        """Send everything queued and return the last message."""
        for delivery_id in self.queued:
            mail.deliver(self.session, delivery_id, self.inbox.append)
        self.queued.clear()
        return self.inbox[-1]

    def status(self, email: str) -> UserStatus:
        self.session.rollback()  # see what other transactions committed
        return self.session.scalars(select(User.status).where(User.email == email)).one()

    def audit(self) -> list[AuditEvent]:
        self.session.rollback()
        return list(self.session.scalars(select(AuditEvent).order_by(AuditEvent.created_at)))


def link_token(message: EmailMessage) -> str:
    match = re.search(r"#(\S+)", message.get_content())
    assert match
    return match[1]
