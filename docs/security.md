# Безопасность и приватность

## Authentication
- Argon2id password hashing.
- Короткоживущий access token; refresh rotation/revocation.
- Email verification/password reset: случайные одноразовые токены, хранить hash, ограничить срок.
- Rate limiting и защита от email enumeration.
- MFA для Gorono admins рекомендуется.

## Authorization
- RBAC + school-level scope на backend.
- Проверять статус ACTIVE.
- Принцип наименьших привилегий.
- Экспорт и просмотр идентифицированных ответов — отдельные permissions и audit.

## Anonymous surveys
Рекомендация: даже администратор Гороно технически не может связать участника с содержимым ответа.
- Eligibility/completion ledger хранится отдельно.
- Anonymous response не содержит respondent_user_id.
- Не создавать общий correlation ID или join key между participant record и response.
- Разнести доступы к данным, минимизировать метаданные/точность timestamps.
- Агрегаты малых групп скрывать, если возможна косвенная идентификация.
- Подтвердить строгость анонимности в `open-decisions.md`.

## Data and operations
- TLS, encrypted backups/disks.
- Секреты вне git.
- Не логировать пароли, токены, PII и ответы.
- Audit log для критических действий.
- Backup вне основного сервера и регулярный restore test.
- DB/Redis не публиковать в интернет.

## Mandatory security tests
Pending/suspended access denied; teacher cannot read another's data; director/deputy cannot read staff answers; cross-school isolation; no self-role escalation; anonymous response has no respondent ID; attempt limit cannot be bypassed.
