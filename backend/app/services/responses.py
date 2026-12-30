"""Answering. Everything is scoped to the caller's own recipient row.

Nothing here writes to the audit log or an ordinary log: for an anonymous survey, a record
of who submitted and when would help someone work out whose answer is whose (ADR 0005).
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import case, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.security import now
from app.models import (
    AnonymousResponse,
    AssignmentRecipient,
    SurveyAssignment,
    SurveyResponse,
    SurveyVersion,
    User,
)
from app.models.enums import AnonymityMode, AssessmentType, AssignmentStatus, Progress
from app.schemas.assignment import (
    AnswerProblem,
    Answers,
    AnswersInput,
    MyAssignment,
    MyAssignmentDetail,
    ResponseOut,
    ReviewState,
    SubmittedResponse,
)
from app.schemas.survey import Line, Marking, Question, QuestionType, Review, SurveyContent
from app.services.option_order import Order, arranged, order_for
from app.services.scoring import TestScoring

MAX_LENGTH = {QuestionType.SHORT_TEXT: 1000, QuestionType.LONG_TEXT: 5000}


# Whoever is answering when the time runs out may still send the answer (ADR 0019).
GRACE = timedelta(minutes=5)


def require_started(assignment: SurveyAssignment) -> None:
    if assignment.opens_at > now():
        details = {"opens_at": assignment.opens_at.isoformat()}
        raise AppError(409, "assignment_not_started", "Not started yet", details=details)


def time_refusal(assignment: SurveyAssignment, *, started: bool) -> AppError | None:
    if assignment.status == AssignmentStatus.PAUSED:
        return AppError(409, "assignment_paused", "This survey is paused")
    ends_at = assignment.due_at
    if ends_at and started:
        ends_at += GRACE
    if assignment.status == AssignmentStatus.CLOSED or (ends_at and ends_at <= now()):
        return AppError(409, "assignment_ended", "This survey has ended")
    return None


def is_over(assignment: SurveyAssignment) -> bool:
    """Whether not even a late answer can arrive any more."""
    return assignment.status == AssignmentStatus.CLOSED or bool(
        assignment.due_at and assignment.due_at + GRACE <= now()
    )


def _is_test(assignment: SurveyAssignment) -> bool:
    return assignment.version.survey.assessment_type == AssessmentType.TEST


def _shows_scores(recipient: AssignmentRecipient) -> bool:
    """Not while another attempt is left: comparing the scores would give the answers away."""
    most = recipient.assignment.max_attempts
    return is_over(recipient.assignment) or bool(most and recipient.attempts_used >= most)


def _review(session: Session, assignment: SurveyAssignment) -> ReviewState | None:
    """The correct answers stay hidden while anybody else is still to take the same test."""
    if not _is_test(assignment):
        return None
    if Marking.model_validate(assignment.version.marking).review == Review.NEVER:
        return ReviewState.NEVER
    others = session.scalars(
        select(SurveyAssignment)
        .join(SurveyAssignment.version)
        .where(
            SurveyVersion.survey_id == assignment.version.survey_id,
            SurveyAssignment.status != AssignmentStatus.CLOSED,
        )
    )
    over = is_over(assignment) and all(is_over(other) for other in others)
    return ReviewState.OPEN if over else ReviewState.LATER


def _refusal(recipient: AssignmentRecipient, *, started: bool) -> AppError | None:
    assignment = recipient.assignment
    refusal = time_refusal(assignment, started=started)
    if refusal:
        return refusal
    if assignment.max_attempts and recipient.attempts_used >= assignment.max_attempts:
        return AppError(409, "attempts_exhausted", "You have already answered this survey")
    return None


def _summary(recipient: AssignmentRecipient, *, has_draft: bool) -> MyAssignment:
    assignment = recipient.assignment
    progress = Progress.SUBMITTED if recipient.attempts_used else Progress.ASSIGNED
    return MyAssignment(
        id=assignment.id,
        title=Line.model_validate(assignment.version.content["title"]),
        assessment_type=assignment.version.survey.assessment_type,
        anonymity_mode=assignment.version.anonymity_mode,
        status=assignment.status,
        due_at=assignment.due_at,
        max_attempts=assignment.max_attempts,
        attempts_used=recipient.attempts_used,
        progress=Progress.STARTED if has_draft else progress,
        can_answer=_refusal(recipient, started=has_draft) is None,
    )


def mine(session: Session, user: User) -> list[MyAssignment]:
    query = (
        select(AssignmentRecipient)
        .join(AssignmentRecipient.assignment)
        .options(
            joinedload(AssignmentRecipient.assignment)
            .joinedload(SurveyAssignment.version)
            .joinedload(SurveyVersion.survey)
        )
        .where(AssignmentRecipient.user_id == user.id, SurveyAssignment.opens_at <= now())
        .order_by(SurveyAssignment.opens_at.desc(), SurveyAssignment.id)
    )
    drafts = set(
        session.scalars(
            select(SurveyResponse.assignment_id).where(
                SurveyResponse.user_id == user.id, SurveyResponse.submitted_at.is_(None)
            )
        )
    )
    return [_summary(r, has_draft=r.assignment_id in drafts) for r in session.scalars(query)]


def _recipient(session: Session, user: User, assignment_id: UUID) -> AssignmentRecipient:
    recipient = session.get(AssignmentRecipient, (assignment_id, user.id))
    # The same answer for "not yours" and "does not exist".
    if not recipient:
        raise AppError(404, "not_found", "Survey not found")
    require_started(recipient.assignment)
    return recipient


def _own(session: Session, recipient: AssignmentRecipient) -> list[SurveyResponse]:
    query = select(SurveyResponse).where(
        SurveyResponse.assignment_id == recipient.assignment_id,
        SurveyResponse.user_id == recipient.user_id,
    )
    return list(session.scalars(query.order_by(SurveyResponse.attempt_number)))


def _content(recipient: AssignmentRecipient) -> SurveyContent:
    return SurveyContent.model_validate(recipient.assignment.version.content)


def _scoring(recipient: AssignmentRecipient) -> TestScoring | None:
    """Only if this person may see what a test has earned. Surveys never tell."""
    if not _is_test(recipient.assignment) or not _shows_scores(recipient):
        return None
    marking = Marking.model_validate(recipient.assignment.version.marking)
    return TestScoring(_content(recipient), marking)


def _order(recipient: AssignmentRecipient) -> Order:
    """For the attempt that comes next, or that has been started."""
    return order_for(
        _content(recipient),
        recipient.assignment_id,
        recipient.user_id,
        recipient.attempts_used + 1,
    )


def detail(session: Session, user: User, assignment_id: UUID) -> MyAssignmentDetail:
    recipient = _recipient(session, user, assignment_id)
    own = _own(session, recipient)
    draft = next((r for r in own if not r.submitted_at), None)
    due_at = recipient.assignment.due_at
    scoring = _scoring(recipient)
    return MyAssignmentDetail(
        **_summary(recipient, has_draft=bool(draft)).__dict__,
        content=arranged(_content(recipient), draft.option_order if draft else _order(recipient)),
        draft=draft.answers if draft else {},
        seconds_left=int((due_at - now()).total_seconds()) if due_at else None,
        grace_seconds=int(GRACE.total_seconds()),
        responses=[
            SubmittedResponse(
                attempt_number=r.attempt_number,
                submitted_at=r.submitted_at,
                score=scoring.of(r.answers) if scoring else None,
            )
            for r in own
            if r.submitted_at
        ],
        review=_review(session, recipient.assignment),
    )


def submitted(session: Session, user: User, assignment_id: UUID, attempt: int) -> ResponseOut:
    recipient = _recipient(session, user, assignment_id)
    for response in _own(session, recipient):
        if response.attempt_number == attempt and response.submitted_at:
            content = arranged(_content(recipient), response.option_order)
            scoring = _scoring(recipient)
            is_open = _review(session, recipient.assignment) == ReviewState.OPEN
            return ResponseOut.model_validate(
                {
                    "content": content,
                    "answers": response.answers,
                    "score": scoring.of(response.answers) if scoring else None,
                    "correct": sorted(id_ for ids in scoring.correct.values() for id_ in ids)
                    if scoring and is_open
                    else None,
                }
            )
    raise AppError(404, "not_found", "Answer not found")


def _valid(question: Question, value: str | list[UUID]) -> bool:
    options = {option.id for option in question.options}
    if question.type == QuestionType.MULTIPLE_CHOICE:
        return isinstance(value, list) and set(value) <= options and len(set(value)) == len(value)
    if not isinstance(value, str):
        return False
    if question.type in MAX_LENGTH:
        return len(value) <= MAX_LENGTH[question.type] and "\x00" not in value
    return value in {str(option) for option in options}


def check(
    content: SurveyContent, answers: Answers, *, complete: bool
) -> tuple[dict[str, str | list[str]], list[AnswerProblem]]:
    """The answers in question order without blanks, and what is wrong with them."""
    clean: dict[str, str | list[str]] = {}
    found = []
    left = dict(answers)
    for question in (q for section in content.sections for q in section.questions):
        value = left.pop(question.id, "")
        if not (value.strip() if isinstance(value, str) else value):
            if complete and question.required:
                found.append(AnswerProblem(question_id=question.id, code="required"))
        elif not _valid(question, value):
            found.append(AnswerProblem(question_id=question.id, code="invalid"))
        elif isinstance(value, str):
            clean[str(question.id)] = value.strip() if complete else value
        else:
            clean[str(question.id)] = [str(o.id) for o in question.options if o.id in value]
    found += [AnswerProblem(question_id=id_, code="invalid") for id_ in left]
    return clean, found


def checked(
    content: SurveyContent, answers: Answers, *, complete: bool
) -> dict[str, str | list[str]]:
    clean, found = check(content, answers, complete=complete)
    if found:
        details = [problem.model_dump(mode="json") for problem in found]
        raise AppError(422, "answers_invalid", "Some answers need attention", details=details)
    return clean


def _start(
    session: Session, user: User, assignment_id: UUID, data: AnswersInput, *, complete: bool
) -> tuple[AssignmentRecipient, dict[str, str | list[str]]]:
    # One writer per assignment: closing it, or a second submission, waits here.
    session.execute(
        select(SurveyAssignment.id)
        .where(SurveyAssignment.id == assignment_id)
        .with_for_update(key_share=True)
    )
    recipient = _recipient(session, user, assignment_id)
    # An anonymous answer leaves no trace until it is sent, so whether it was started before
    # the end is not known. The same rule for all: after the end, the page no longer opens.
    refusal = _refusal(recipient, started=True)
    if refusal:
        raise refusal
    if data.attempt != recipient.attempts_used + 1:
        raise AppError(409, "attempt_conflict", "This attempt has already been submitted")
    return recipient, checked(_content(recipient), data.answers, complete=complete)


def _is_anonymous(recipient: AssignmentRecipient) -> bool:
    return recipient.assignment.version.anonymity_mode == AnonymityMode.ANONYMOUS


def _store(
    session: Session, recipient: AssignmentRecipient, answers: dict[str, str | list[str]]
) -> SurveyResponse:
    attempt = recipient.attempts_used + 1
    response = next((r for r in _own(session, recipient) if r.attempt_number == attempt), None)
    if not response:
        response = SurveyResponse(
            assignment_id=recipient.assignment_id,
            user_id=recipient.user_id,
            attempt_number=attempt,
            option_order=_order(recipient),
        )
        session.add(response)
    response.answers = answers
    return response


def save_draft(session: Session, user: User, assignment_id: UUID, data: AnswersInput) -> None:
    recipient, answers = _start(session, user, assignment_id, data, complete=False)
    if _is_anonymous(recipient):
        raise AppError(409, "anonymous_draft", "Drafts of anonymous answers are not stored")
    _store(session, recipient, answers)
    session.commit()


def submit(session: Session, user: User, assignment_id: UUID, data: AnswersInput) -> None:
    recipient, answers = _start(session, user, assignment_id, data, complete=True)
    ledger = update(AssignmentRecipient).where(AssignmentRecipient.assignment_id == assignment_id)
    if _is_anonymous(recipient):
        session.add(AnonymousResponse(assignment_id=assignment_id, answers=answers))
        # PostgreSQL stamps every row with the transaction that wrote it. Rewriting the whole
        # ledger gives all recipients the same stamp, so it cannot be matched to the answer.
    else:
        _store(session, recipient, answers).submitted_at = now()
        ledger = ledger.where(AssignmentRecipient.user_id == user.id)
    session.flush()
    mine_only = case((AssignmentRecipient.user_id == user.id, 1), else_=0)
    session.execute(
        ledger.values(attempts_used=AssignmentRecipient.attempts_used + mine_only),
        execution_options={"synchronize_session": False},
    )
    session.commit()
