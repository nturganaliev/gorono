# Логическая модель БД

Точные типы и ограничения уточняются в миграциях.

## Таблицы
- `places`: область, районы, сёла и их координаты; `school_locations`: код ОКПО → координаты (ADR 0012).
- `site_texts`: key, locale, text — тексты сайта и писем, которые изменил администратор; нет строки — исходный текст (ADR 0013).
- `schools`: id, code, name_ru, name_ky, address, is_active, timestamps.
- `users`: id, email unique, password_hash, names, preferred_locale, status, email_verified_at, timestamps.
- `school_memberships`: id, user_id, school_id (NULL только у GORONO_ADMIN и DEVELOPMENT_SPECIALIST), role, status (PENDING/ACTIVE/REJECTED/ENDED), can_view_answers (только GORONO_ADMIN, ADR 0007), approved_by, approved_at, ended_at. Смена роли или школы завершает строку и создаёт новую.
- `auth_sessions`, `refresh_tokens`, `user_tokens`: входы и одноразовые токены, только hash (ADR 0003).
- `surveys`: id, code, assessment_type (SURVEY/TEST), category_id (необязательно, только у опросов), kind, anonymity_mode, status (DRAFT/PUBLISHED/ARCHIVED), draft (JSON: языки, тексты, разделы, вопросы), marking (JSON: баллы и правильные ответы по id варианта, правила теста; ADR 0015, 0021), revision, published_revision, created_by.
- `survey_categories`: id, name_ru, name_ky (уникальны), description_ru, description_ky, template (JSON: столбцы и правила таблицы Excel, ADR 0022), is_active.
- `survey_versions`: id, survey_id, version_number, anonymity_mode, content и marking (неизменяемый снимок, защищён триггером), published_by, created_at; unique(survey_id, version_number).
- `survey_assignments`: id, survey_version_id, status (ACTIVE/PAUSED/CLOSED), opens_at, due_at, max_attempts (NULL — без ограничений), channel (ACCOUNTS/PUBLIC), public_code и response_limit (только для публичной ссылки, ADR 0020), created_by.
- `assignment_targets`: assignment_id и ровно одно из school_id, role, user_id.
- `assignment_recipients`: PK(assignment_id, user_id), school_id и role на момент назначения, attempts_used.
- `responses`: именные ответы. assignment_id + user_id (FK на получателя), attempt_number, answers (JSON), option_order (JSON: порядок вариантов, который видел человек, ADR 0018), submitted_at (NULL — черновик).
- `anonymous_responses`: только id, assignment_id, answers (ADR 0005).
- `public_responses`: ответы с именем по публичной ссылке: id, assignment_id, full_name (не проверено), answers, option_order, created_at (ADR 0020).
- `notifications`: id, user_id, type, assignment_id, read_at, created_at. Текст строится из опроса (ADR 0006).
- `email_deliveries`: user_id, template, assignment_id (только для писем об опросах), status, attempts, sent_at. Адрес и токен не копируются.
- `audit_events`: actor, action, entity, school scope, details (только id, роли и имена полей), timestamp.

## Ключевые ограничения
- Published survey versions immutable.
- Assignment ссылается на конкретную версию.
- Отправка ответа и изменение статуса прохождения — атомарная операция.
- Анонимные ответы хранятся в отдельной таблице без user_id и времени; триггер не даёт смешать их с именными.
- Для анонимных ответов запрещён общий correlation id с recipient ledger.
- Не использовать cascade delete для исторических данных.
- Индексы: email unique; memberships(school_id,role,status); assignments(status,due_at); recipients(user_id); responses(assignment_id,user_id,attempt_number); notifications(user_id,created_at), notifications(assignment_id,user_id).
