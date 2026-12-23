# Доменная модель

## Агрегаты
- Organization: School, User, SchoolMembership.
- Survey: Survey, SurveyVersion, Section, Question, QuestionOption.
- Assignment: SurveyAssignment, AssignmentTarget, AssignmentRecipient.
- Response: Response, Answer, ParticipationRecord.
- Communication: Notification, EmailDelivery.
- Governance: AuditEvent.

## Правила
- В первой версии пользователь имеет одну активную школу и одну основную роль (предложение, требует подтверждения).
- Роль/школа утверждаются Гороно.
- Survey — стабильная сущность; каждая публикация — immutable SurveyVersion.
- Assignment ссылается на конкретную версию.
- Response ссылается на assignment и версию.
- Повторные попытки хранятся отдельно.
- В анонимном режиме содержимое ответа не должно содержать respondent user id или общий join key к записи участника.
