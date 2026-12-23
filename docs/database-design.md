# Логическая модель БД

Точные типы и ограничения уточняются в миграциях.

## Таблицы
- `schools`: id, code, name_ru, name_ky, address, is_active, timestamps.
- `users`: id, email unique, password_hash, names, preferred_locale, status, email_verified_at, timestamps.
- `school_memberships`: id, user_id, school_id (NULL только у GORONO_ADMIN), role, status (PENDING/ACTIVE/REJECTED/ENDED), approved_by, approved_at, ended_at. Смена роли или школы завершает строку и создаёт новую.
- `auth_sessions`, `refresh_tokens`, `user_tokens`: входы и одноразовые токены, только hash (ADR 0003).
- `surveys`: id, code, kind, anonymity_mode, status (DRAFT/PUBLISHED/ARCHIVED), draft (JSON: языки, тексты, разделы, вопросы), revision, published_revision, created_by.
- `survey_versions`: id, survey_id, version_number, anonymity_mode, content (неизменяемый снимок, защищён триггером), published_by, created_at; unique(survey_id, version_number).
- `survey_assignments`: id, survey_version_id, start/due dates, max_attempts, status.
- `assignment_targets`: assignment_id, target_type (SCHOOL/ROLE/USER), соответствующие target fields; ровно один тип цели на строку.
- `assignment_recipients`: assignment_id, user_id, participation_status, timestamps; unique(assignment_id,user_id).
- `responses`: id, assignment_id, survey_version_id, attempt_number, respondent_user_id nullable, status, submitted_at.
- `answers`: id, response_id, question reference, value_json.
- `notifications`: id, user_id, type, payload, read_at, created_at.
- `email_deliveries`: user_id, template, status, attempts, sent_at. Адрес и токен не копируются.
- `audit_events`: actor, action, entity, school scope, details (только id, роли и имена полей), timestamp.

## Ключевые ограничения
- Published survey versions immutable.
- Assignment ссылается на конкретную версию.
- Отправка ответа и изменение статуса прохождения — атомарная операция.
- Для anonymous response `respondent_user_id` всегда NULL.
- Для анонимных ответов запрещён общий correlation id с recipient ledger.
- Не использовать cascade delete для исторических данных.
- Индексы: email unique; memberships(school_id,role,status); assignments(status,due_at); recipients(assignment_id,status); responses(assignment_id,submitted_at); notifications(user_id,read_at).
