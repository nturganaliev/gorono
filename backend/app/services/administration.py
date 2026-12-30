"""What only Gorono may do. Routers admit active Gorono admins; every change is audited."""

import secrets
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Select, func, select, update
from sqlalchemy import delete as delete_from
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password, hash_passwords, now, readable_password
from app.models import (
    AssignmentRecipient,
    AuthSession,
    EmailDelivery,
    Notification,
    Place,
    RecoveryCode,
    RefreshToken,
    School,
    SchoolLocation,
    SchoolMembership,
    SurveyResponse,
    User,
    UserToken,
)
from app.models.enums import (
    EmailTemplate,
    Locale,
    MembershipStatus,
    Role,
    TokenPurpose,
    UserStatus,
)
from app.repositories import users
from app.schemas.organization import (
    MAX_IMPORT,
    DetailsInput,
    InvitationInput,
    MembershipInput,
    NewUserInput,
    PersonPassword,
    PublicSchool,
    SchoolInput,
    SchoolPoint,
)
from app.services import accounts, assignments, audit, mail, second_step, sessions
from app.workers.queue import enqueue_email


def _save_school(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError(409, "school_code_taken", "This school code is in use") from exc


def _require_place(session: Session, place_id: UUID | None) -> None:
    if place_id and not session.get(Place, place_id):
        raise AppError(422, "place_unknown", "Choose the place again")


def create_school(session: Session, actor: User, data: SchoolInput) -> School:
    _require_place(session, data.place_id)
    school = School(**data.model_dump())
    session.add(school)
    _save_school(session)
    audit.record(
        session, "school.created", "school", school.id, actor=actor.id, school_id=school.id
    )
    session.commit()
    return school


def update_school(session: Session, actor: User, school_id: UUID, data: SchoolInput) -> School:
    school = session.get(School, school_id, with_for_update=True)
    if not school:
        raise AppError(404, "not_found", "School not found")
    _require_place(session, data.place_id)
    changed = [name for name, value in data.model_dump().items() if getattr(school, name) != value]
    if changed:
        action = "school.updated"
        if "is_active" in changed:
            action = "school.restored" if data.is_active else "school.archived"
        for name in changed:
            setattr(school, name, getattr(data, name))
        _save_school(session)
        audit.record(
            session,
            action,
            "school",
            school.id,
            actor=actor.id,
            school_id=school.id,
            fields=changed,
        )
        session.commit()
    return school


def school_points(session: Session) -> list[SchoolPoint]:
    """Active schools on the map: their own position, or the middle of their village or city."""
    query = (
        select(School.id, SchoolLocation, Place)
        .outerjoin(SchoolLocation, SchoolLocation.code == School.code)
        .outerjoin(Place, Place.id == School.place_id)
        .where(School.is_active)
        .order_by(School.name_ru, School.id)
    )
    points = []
    for school_id, own, place in session.execute(query):
        at = own or place
        if at and at.latitude is not None and at.longitude is not None:
            points.append(
                SchoolPoint(
                    school_id=school_id,
                    latitude=at.latitude,
                    longitude=at.longitude,
                    exact=own is not None,
                )
            )
    return points


def staff_counts(session: Session) -> dict[UUID | None, int]:
    query = (
        select(SchoolMembership.school_id, func.count())
        .where(SchoolMembership.status != MembershipStatus.ENDED)
        .group_by(SchoolMembership.school_id)
    )
    return {school_id: count for school_id, count in session.execute(query)}


def delete_school(session: Session, actor: User, school_id: UUID) -> None:
    """With everybody who works there and their answers (ADR 0011)."""
    assignments.lock_audience(session)
    school = session.get(School, school_id, with_for_update=True)
    if not school:
        raise AppError(404, "not_found", "School not found")
    staff = session.scalars(
        select(SchoolMembership.user_id).where(
            SchoolMembership.school_id == school_id,
            SchoolMembership.status != MembershipStatus.ENDED,
        )
    ).all()
    _erase(session, staff)
    # People who have moved to another school stay, and so do their answers.
    session.execute(delete_from(SchoolMembership).where(SchoolMembership.school_id == school_id))
    session.execute(
        update(AssignmentRecipient)
        .where(AssignmentRecipient.school_id == school_id)
        .values(school_id=None)
    )
    code = school.code  # its name goes, so this is what the log can still show
    try:
        session.execute(delete_from(School).where(School.id == school_id))
    except IntegrityError as exc:  # somebody registered at the same moment
        raise AppError(409, "try_again", "Somebody has just been added to the school") from exc
    audit.record(
        session,
        "school.deleted",
        "school",
        school_id,
        actor=actor.id,
        code=code,
        people=len(staff),
    )
    session.commit()


def _erase(session: Session, user_ids: Sequence[UUID]) -> None:
    """Accounts and their named answers. Anonymous answers stay: nobody knows whose they are."""
    logins = select(AuthSession.id).where(AuthSession.user_id.in_(user_ids))
    session.execute(delete_from(RefreshToken).where(RefreshToken.session_id.in_(logins)))
    for model in (
        SurveyResponse,
        AssignmentRecipient,
        Notification,
        EmailDelivery,
        UserToken,
        RecoveryCode,
        AuthSession,
        SchoolMembership,
    ):
        session.execute(delete_from(model).where(model.user_id.in_(user_ids)))
    session.execute(delete_from(User).where(User.id.in_(user_ids)))


CORRECTABLE = (
    UserStatus.EMAIL_UNVERIFIED,
    UserStatus.PENDING_APPROVAL,
    UserStatus.ACTIVE,
    UserStatus.SUSPENDED,
)


def _target(session: Session, actor: User, user_id: UUID) -> tuple[User, SchoolMembership]:
    if user_id == actor.id:
        # Also means the last admin cannot lock everyone out.
        raise AppError(409, "own_account", "Another administrator must change your account")
    assignments.lock_audience(session)
    user = users.by_id_locked(session, user_id)
    if not user or not user.membership:
        raise AppError(404, "not_found", "User not found")
    if user.is_first_admin:
        raise AppError(409, "first_admin", "Only they can change their account")
    return user, user.membership


def _require(user: User, *allowed: UserStatus) -> None:
    if user.status not in allowed:
        raise AppError(409, "wrong_status", "The account status has changed")


def _require_active_school(session: Session, school_id: UUID | None) -> None:
    if school_id:
        school = session.get(School, school_id)
        if not school or not school.is_active:
            raise AppError(409, "school_unavailable", "The school is archived or missing")


def _require_no_director(
    session: Session, role: Role, school_id: UUID | None, user: User | None = None
) -> None:
    """One director per school. The audience lock keeps two from being made at once."""
    if role != Role.SCHOOL_DIRECTOR or not school_id:
        return
    for director in users.directors(session, school_id):
        if user is None or director.id != user.id:
            name = " ".join(filter(None, [director.last_name, director.first_name]))
            raise AppError(
                409, "director_taken", "The school already has a director", details={"name": name}
            )


WAITING = (UserStatus.EMAIL_UNVERIFIED, UserStatus.PENDING_APPROVAL)


def approve(session: Session, actor: User, user_id: UUID) -> User:
    user, membership = _target(session, actor, user_id)
    # REJECTED too: otherwise a mistaken rejection could never be undone.
    _require(user, *WAITING, UserStatus.REJECTED)
    _let_in(session, actor, user, membership)
    session.commit()
    return user


def _let_in(session: Session, actor: User, user: User, membership: SchoolMembership) -> None:
    """Also before the email is confirmed: the letter may never come, and the administrator
    knows the person."""
    _require_active_school(session, membership.school_id)
    _require_no_director(session, membership.role, membership.school_id, user)
    accounts.spend_tokens(session, user, TokenPurpose.VERIFY_EMAIL)
    user.status = UserStatus.ACTIVE
    membership.status = MembershipStatus.ACTIVE
    membership.approved_by = actor.id
    membership.approved_at = now()
    _record(
        session,
        actor,
        user,
        membership,
        "user.approved",
        role=membership.role,
        email_confirmed=user.email_verified_at is not None,
    )


def _unusable_password() -> str:
    return hash_password(secrets.token_urlsafe())  # of a password known to nobody


def invite(session: Session, actor: User, data: NewUserInput) -> User:
    """Approved from the start; the person chooses the password through the emailed link."""
    assignments.lock_audience(session)
    user = _invite(session, actor, data, _unusable_password())
    delivery = mail.queue(session, user.id, EmailTemplate.INVITATION)
    session.commit()
    enqueue_email(delivery)
    return user


def add_with_password(
    session: Session, actor: User, data: NewUserInput, *, change_at_login: bool
) -> str:
    """No letter: the administrator passes the password on."""
    assignments.lock_audience(session)
    password = readable_password()
    user = _invite(session, actor, data, hash_password(password), by="password")
    user.must_change_password = change_at_login
    session.commit()
    return password


def invite_many(session: Session, actor: User, people: list[InvitationInput]) -> int:
    """All or nobody, so a failure never leaves the question of who was invited."""
    assignments.lock_audience(session)
    password_hash = _unusable_password()  # hashing is slow on purpose: once is enough
    added = [_invite(session, actor, data, password_hash) for data in people]
    deliveries = [mail.queue(session, user.id, EmailTemplate.INVITATION) for user in added]
    session.commit()
    for delivery in deliveries:
        enqueue_email(delivery, bulk=True)
    return len(deliveries)


def add_many_with_passwords(
    session: Session, actor: User, people: list[InvitationInput], *, change_at_login: bool
) -> list[PersonPassword]:
    """The same people without letters: the administrator passes the passwords on."""
    passwords = [readable_password() for _ in people]
    hashes = hash_passwords(passwords)  # before the lock, as it takes seconds
    assignments.lock_audience(session)
    added = []
    for data, password_hash in zip(people, hashes, strict=True):
        user = _invite(session, actor, data, password_hash, by="password")
        user.must_change_password = change_at_login
        added.append(user)
    session.commit()
    return _handed_out(added, passwords)


def _full_name(user: User) -> str:
    return " ".join(filter(None, [user.last_name, user.first_name, user.middle_name]))


def _handed_out(people: list[User], passwords: list[str]) -> list[PersonPassword]:
    found = []
    for user, password in zip(people, passwords, strict=True):
        membership = user.membership
        assert membership  # noqa: S101 - everyone here has just been given or checked for one
        school = PublicSchool.model_validate(membership.school) if membership.school else None
        found.append(
            PersonPassword(
                name=_full_name(user),
                role=membership.role,
                school=school,
                email=user.email,
                locale=user.preferred_locale,
                password=password,
            )
        )
    return found


def _not_entered(session: Session, query: Select[User]) -> list[User]:
    """Those of the list who were added but never signed in. Administrators are done singly."""
    found = [
        user
        for user in session.scalars(query.with_for_update(of=User)).unique()
        if user.is_invited and user.membership and user.membership.role != Role.GORONO_ADMIN
    ]
    if not found:
        raise AppError(409, "nobody_waiting", "Everyone in the list has signed in")
    if len(found) > MAX_IMPORT:
        raise AppError(422, "too_many_people", f"More than {MAX_IMPORT} people")
    return sorted(found, key=_full_name)


def resend_invitations(session: Session, actor: User, query: Select[User]) -> int:
    people = _not_entered(session, query)
    deliveries = [mail.queue(session, user.id, EmailTemplate.INVITATION) for user in people]
    for user in people:
        if user.membership:
            _record(
                session, actor, user, user.membership, "user.invited", role=user.membership.role
            )
    session.commit()
    for delivery in deliveries:
        enqueue_email(delivery, bulk=True)
    return len(deliveries)


def set_temporary_passwords(
    session: Session, actor: User, query: Select[User], *, change_at_login: bool
) -> list[PersonPassword]:
    """For people whose letters never came, or whose list of passwords was lost."""
    people = _not_entered(session, query)
    passwords = [readable_password() for _ in people]
    for user, password_hash in zip(people, hash_passwords(passwords), strict=True):
        _replace_password(session, actor, user, password_hash, change_at_login=change_at_login)
    session.commit()
    return _handed_out(people, passwords)


def _invite(
    session: Session, actor: User, data: NewUserInput, password_hash: str, by: str = "email"
) -> User:
    _require_active_school(session, data.school_id)
    _require_no_director(session, data.role, data.school_id)
    taken = AppError(409, "email_taken", "This email is already registered")
    user = users.by_email(session, data.email, lock=True)
    if user is None:
        user = User(email=data.email)
        session.add(user)
    elif user.status != UserStatus.EMAIL_UNVERIFIED:
        raise taken
    elif user.membership:
        # A registration nobody confirmed: replaced, with whatever password it had.
        user.membership.status = MembershipStatus.ENDED
        user.membership.ended_at = now()
    user.status = UserStatus.ACTIVE
    user.password_hash = password_hash
    user.last_name = data.last_name
    user.first_name = data.first_name
    user.middle_name = data.middle_name
    user.preferred_locale = data.locale
    try:
        session.flush()
    except IntegrityError as exc:  # registered at the same moment
        raise taken from exc
    membership = SchoolMembership(
        user_id=user.id,
        school_id=data.school_id,
        role=data.role,
        status=MembershipStatus.ACTIVE,
        approved_by=actor.id,
        approved_at=now(),
    )
    session.add(membership)
    session.flush()
    action = "user.invited" if by == "email" else "user.added"
    _record(session, actor, user, membership, action, role=membership.role)
    return user


def resend_invitation(session: Session, actor: User, user_id: UUID) -> User:
    user, membership = _target(session, actor, user_id)
    if user.status in WAITING:  # a new password for someone means letting them in
        _let_in(session, actor, user, membership)
    if not user.is_invited:
        raise AppError(409, "wrong_status", "The account status has changed")
    delivery = mail.queue(session, user.id, EmailTemplate.INVITATION)
    _finish(session, actor, user, membership, "user.invited", role=membership.role)
    enqueue_email(delivery)
    return user


def correct_details(session: Session, actor: User, user_id: UUID, data: DetailsInput) -> User:
    """The name and email. Whoever reads the new mailbox can take the account over."""
    user, membership = _target(session, actor, user_id)
    _require(user, *CORRECTABLE)
    changed = accounts.changed_details(user, data)
    if not changed:
        return user
    mine = actor.membership and actor.membership.can_view_answers
    if "email" in changed and membership.can_view_answers and not mine:
        # Or this would be a way to answers that the actor may not see.
        raise AppError(403, "answers_email", "Only someone with this access can change it")
    accounts.rewrite_details(session, user, data, changed)
    delivery = None
    if "email" in changed:
        letter = EmailTemplate.INVITATION if user.is_invited else EmailTemplate.EMAIL_CHANGED
        if user.status == UserStatus.EMAIL_UNVERIFIED:
            letter = EmailTemplate.VERIFY_EMAIL
        if user.status != UserStatus.SUSPENDED:
            delivery = mail.queue(session, user.id, letter)
    _finish(session, actor, user, membership, "user.details_changed", fields=changed)
    if delivery:
        enqueue_email(delivery)
    return user


def send_password_reset(session: Session, actor: User, user_id: UUID) -> User:
    """The person chooses the password, so nobody else ever knows it."""
    user, membership = _target(session, actor, user_id)
    if user.status in WAITING:  # a new password for someone means letting them in
        _let_in(session, actor, user, membership)
    if user.status != UserStatus.ACTIVE or user.is_invited:
        raise AppError(409, "wrong_status", "The account status has changed")
    delivery = mail.queue(session, user.id, EmailTemplate.RESET_BY_ADMIN)
    _finish(session, actor, user, membership, "user.password_reset_sent")
    enqueue_email(delivery)
    return user


def set_temporary_password(
    session: Session, actor: User, user_id: UUID, *, change_at_login: bool
) -> str:
    """For somebody who cannot read their email, invited people included.

    The administrator passes the password on.
    """
    user, membership = _target(session, actor, user_id)
    _require(user, *WAITING, UserStatus.ACTIVE)
    if membership.role == Role.GORONO_ADMIN:
        # Or one administrator could sign in as another.
        raise AppError(409, "administrator_password", "Administrators get a link instead")
    if user.status in WAITING:  # a new password for someone means letting them in
        _let_in(session, actor, user, membership)
    password = readable_password()
    _replace_password(
        session, actor, user, hash_password(password), change_at_login=change_at_login
    )
    session.commit()
    return password


def _replace_password(
    session: Session, actor: User, user: User, password_hash: str, *, change_at_login: bool
) -> None:
    user.password_hash = password_hash
    user.must_change_password = change_at_login
    accounts.spend_tokens(session, user, TokenPurpose.RESET_PASSWORD, TokenPurpose.INVITATION)
    sessions.revoke_all(session, user.id)
    audit.record(
        session,
        "user.temporary_password_set",
        "user",
        user.id,
        actor=actor.id,
        school_id=user.membership.school_id if user.membership else None,
        change_at_login=change_at_login,
    )


def set_second_step(session: Session, actor: User, user_id: UUID, *, on: bool) -> User:
    """On: the person connects a phone at the next request. Off: also for a lost phone."""
    user, membership = _target(session, actor, user_id)
    _require(user, *CORRECTABLE)
    if user.second_step_on == on:
        return user
    if on:
        user.second_step_on = True
    else:
        if membership.role == Role.GORONO_ADMIN and user.mfa_enabled:
            # Or one stolen administrator's account would open the others.
            raise AppError(409, "administrator_second_step", "Only they can turn it off")
        second_step.forget(session, user)
    action = "user.second_step_demanded" if on else "user.second_step_removed"
    return _finish(session, actor, user, membership, action)


def reject(session: Session, actor: User, user_id: UUID) -> User:
    user, membership = _target(session, actor, user_id)
    _require(user, UserStatus.PENDING_APPROVAL)
    user.status = UserStatus.REJECTED
    membership.status = MembershipStatus.REJECTED
    sessions.revoke_all(session, user.id)
    return _finish(session, actor, user, membership, "user.rejected")


def suspend(session: Session, actor: User, user_id: UUID) -> User:
    user, membership = _target(session, actor, user_id)
    _require(user, UserStatus.ACTIVE)
    user.status = UserStatus.SUSPENDED
    sessions.revoke_all(session, user.id)
    return _finish(session, actor, user, membership, "user.suspended")


def unsuspend(session: Session, actor: User, user_id: UUID) -> User:
    user, membership = _target(session, actor, user_id)
    _require(user, UserStatus.SUSPENDED)
    user.status = UserStatus.ACTIVE
    return _finish(session, actor, user, membership, "user.unsuspended")


def delete(session: Session, actor: User, user_id: UUID) -> None:
    """For good (ADR 0011). Never one's own account, so an administrator always remains."""
    user, membership = _target(session, actor, user_id)
    school_id, role = membership.school_id, membership.role
    try:
        _erase(session, [user.id])
    except IntegrityError as exc:  # they did something at the same moment
        raise AppError(409, "try_again", "The person was using the site just now") from exc
    audit.record(
        session, "user.deleted", "user", user_id, actor=actor.id, school_id=school_id, role=role
    )
    session.commit()


def change_membership(session: Session, actor: User, user_id: UUID, data: MembershipInput) -> User:
    user, old = _target(session, actor, user_id)
    _require(user, *CORRECTABLE)
    if (old.role, old.school_id) == (data.role, data.school_id):
        return user
    _require_active_school(session, data.school_id)
    status = old.status
    approved = status == MembershipStatus.ACTIVE
    if approved:  # the others are checked when they are approved
        _require_no_director(session, data.role, data.school_id, user)
    old.status = MembershipStatus.ENDED
    old.ended_at = now()
    session.flush()  # free the one-current-membership index first
    new = SchoolMembership(
        user_id=user.id,
        school_id=data.school_id,
        role=data.role,
        status=status,
        approved_by=actor.id if approved else None,
        approved_at=now() if approved else None,
    )
    session.add(new)
    return _finish(
        session,
        actor,
        user,
        new,
        "user.membership_changed",
        from_role=old.role,
        to_role=new.role,
        from_school=str(old.school_id) if old.school_id else None,
    )


def set_answers_access(session: Session, actor: User, user_id: UUID, *, allowed: bool) -> User:
    if not actor.membership or not actor.membership.can_view_answers:
        raise AppError(403, "answers_restricted", "Only someone with this access can give it")
    user, membership = _target(session, actor, user_id)
    _require(user, UserStatus.ACTIVE, UserStatus.SUSPENDED)
    return _set_answers_access(session, actor.id, user, membership, allowed=allowed)


def restore_answers_access(session: Session, email: str) -> User:
    """From the server's command line, for when nobody with this access is left."""
    found = users.by_email(session, email)
    user = users.by_id_locked(session, found.id) if found else None
    if not user or not user.membership or user.status != UserStatus.ACTIVE:
        raise AppError(404, "not_found", "No active user with this email")
    return _set_answers_access(session, None, user, user.membership, allowed=True)


def _set_answers_access(
    session: Session,
    actor_id: UUID | None,
    user: User,
    membership: SchoolMembership,
    *,
    allowed: bool,
) -> User:
    if membership.role != Role.GORONO_ADMIN:
        raise AppError(409, "administrators_only", "Only administrators can see answers")
    if membership.can_view_answers != allowed:
        membership.can_view_answers = allowed
        action = "user.answers_granted" if allowed else "user.answers_revoked"
        audit.record(session, action, "user", user.id, actor=actor_id)
        session.commit()
    return user


def _finish(
    session: Session,
    actor: User,
    user: User,
    membership: SchoolMembership,
    action: str,
    **details: str | list[str] | bool | None,
) -> User:
    _record(session, actor, user, membership, action, **details)
    session.commit()
    return user


def _record(
    session: Session,
    actor: User,
    user: User,
    membership: SchoolMembership,
    action: str,
    **details: str | list[str] | bool | None,
) -> None:
    if user.status == UserStatus.ACTIVE:
        assignments.enrol_user(session, user.id)
    audit.record(
        session, action, "user", user.id, actor=actor.id, school_id=membership.school_id, **details
    )


def bootstrap_admin(
    session: Session, *, email: str, password: str, last_name: str, first_name: str
) -> User:
    if users.admin_exists(session):
        raise AppError(409, "admin_exists", "An administrator exists: grant the role in the UI")
    if users.by_email(session, email):
        raise AppError(409, "email_taken", "This email is already registered")
    user = User(
        email=email,
        password_hash=hash_password(password),
        last_name=last_name,
        first_name=first_name,
        preferred_locale=Locale.ru,
        status=UserStatus.ACTIVE,
        email_verified_at=now(),
        is_first_admin=True,
    )
    session.add(user)
    session.flush()
    session.add(
        SchoolMembership(
            user_id=user.id,
            role=Role.GORONO_ADMIN,
            status=MembershipStatus.ACTIVE,
            can_view_answers=True,  # somebody has to be able to give it to others
            approved_at=now(),
        )
    )
    audit.record(session, "user.admin_bootstrapped", "user", user.id, actor=None)
    session.commit()
    return user
