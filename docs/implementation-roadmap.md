# План реализации

## Phase 0 — Discovery
- Получить и изучить четыре исходные Google Forms.
- Утвердить типы вопросов/ветвления.
- Утвердить строгую анонимность, timezone, retention, RPO/RTO.
- ADR по стеку, auth, модели ответов.

## Phase 1 — Foundation
Статус: реализовано и проверено локально 2026-12-23. CI проходит на GitHub.

- Monorepo, frontend/backend skeleton.
- Dockerfiles, Compose dev, healthchecks.
- PostgreSQL, Alembic.
- CI: lint, typecheck, tests, build.

## Phase 2 — Identity and organization
Статус: реализовано и проверено локально 2026-12-23. Автоматических E2E-тестов в браузере пока нет: сценарий пройден вручную.

- CRUD школ.
- Self-registration, email verification, approval.
- Role/membership management, bootstrap Gorono admin.
- Audit log.

## Phase 3 — Survey builder
Статус: реализовано и проверено локально 2026-12-23, в том числе на четырёх действующих формах.

- Drafts, versions, ru/ky, question validation.
- Immutable publish.

## Phase 4 — Assignment and response
Статус: реализовано и проверено локально 2026-12-24.

- Target rules and recipient deduplication.
- User assignment list, draft, submit, attempts.

## Phase 5 — Dashboards and notifications
Статус: реализовано и проверено локально 2026-12-28. Письма проверены в Mailpit; настоящий SMTP не выбран (D-08).

- Director/deputy status dashboards.
- In-app notifications and email reminders.
- Tests proving no answer access.

## Phase 6 — Analytics and exports
Статус: реализовано и проверено локально 2026-12-28.

- Aggregates, filters, charts, CSV/XLSX.
- Anonymous aggregation safeguards.

## Phase 7 — Production hardening
- Nginx/TLS, backup/restore, monitoring.
- Security review and operational runbook.

## Assessments — опросы с баллами и тесты знаний
Каждый этап начинается после согласования с владельцем.

| Этап | Что | Статус |
|---|---|---|
| 1 | Вид «опрос/тест», защищённое хранение баллов и правильных ответов (ADR 0015) | Реализовано и проверено локально 2026-12-30 |
| 2 | Общая загрузка вопросов из Excel (ADR 0016) | Реализовано и проверено локально 2026-12-30 |
| 3 | Шаблон опроса и баллы (ADR 0017) | Реализовано и проверено локально 2026-12-30 |
| 4 | Случайный порядок вариантов (ADR 0018) | Реализовано и проверено локально 2026-12-30 |
| 5 | Время начала и окончания (ADR 0019) | Реализовано и проверено локально 2026-12-30 |
| 6 | Публичные ссылки (ADR 0020) | Реализовано и проверено локально 2026-12-30 |
| 7 | Тесты знаний (ADR 0021) | Реализовано и проверено локально 2026-12-30 |
| 8 | Категории опросов (ADR 0022) | Реализовано и проверено локально 2026-12-30 |

Не переходить дальше, пока acceptance criteria и тесты текущей фазы не пройдены.
