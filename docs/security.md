# Безопасность и приватность

## Authentication
- Argon2id password hashing.
- Короткоживущий access token; refresh rotation/revocation.
- Email verification/password reset: случайные одноразовые токены, хранить hash, ограничить срок.
- Rate limiting и защита от email enumeration.
- Второй шаг входа обязателен для администраторов Гороно. Его можно отключить в «Настройках», но с настоящими данными он должен быть включён (ADR 0009). Остальным людям его включают по выбору.
- Администратор может насовсем удалить любого человека, кроме себя, и любую школу вместе с сотрудниками и их ответами с именем (ADR 0011). Вернуть данные можно только из резервной копии, поэтому копии обязательны.
- Администратор может активировать человека, который не подтвердил email: кнопкой «Одобрить» или новым паролем. В журнале остаётся `email_confirmed: false`. Администратором такой аккаунт не станет, пока адрес не подтверждён.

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

## Проверка перед production (Phase 7, 2026-12-28)
| Что нашли | Что сделано |
|---|---|
| Не было HTTPS, CSP, HSTS и запрета кэшировать ответы API | Nginx (`deploy/web/`) |
| Приложение владело таблицами и могло снять защиту | Отдельная роль БД `gorono_app` |
| Журнал действий можно было изменить в базе | Триггер запрещает |
| Ошибка настройки выводила в журнал пароли из окружения | Значения скрыты |
| Отказ почтового сервера выводил в журнал email | Пишется только вид ошибки |
| Небезопасные настройки не мешали запуску | Production с ними не запускается |
| Известные уязвимости библиотек | Не найдены; проверка каждую неделю (`audit.yml`) |

Независимая проверка (pentest) не проводилась.

## Mandatory security tests
Pending/suspended access denied; teacher cannot read another's data; director/deputy cannot read staff answers; cross-school isolation; no self-role escalation; anonymous response has no respondent ID; attempt limit cannot be bypassed; баллы и правильные ответы не попадают к отвечающим (`tests/test_marking.py`), правильные ответы теста видны только после его окончания у всех (`tests/test_knowledge.py`).
