# Архитектура

## Подход
Модульный монолит: отдельные frontend/backend приложения и отдельный background worker. Не начинать с микросервисов без измеримой причины.

## Компоненты
- Frontend: Next.js + TypeScript, ru/ky, responsive UI.
- Backend: FastAPI, `/api/v1`, слои routers/schemas/services/repositories.
- DB: PostgreSQL, SQLAlchemy, Alembic.
- Background jobs: Redis + Celery (предлагается, проверить в ADR).
- Reverse proxy: Nginx с TLS.
- Deployment: Docker Compose на сервере Гороно.

## Контекст
```mermaid
flowchart LR
  U[Гороно / Директор / Завуч / Преподаватель] --> WEB[Next.js]
  WEB --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  API --> Q[(Redis)]
  Q --> W[Worker]
  W --> MAIL[SMTP]
```

## Backend modules
1. Identity & Access
2. Organization (schools, memberships)
3. Survey Builder (surveys, versions, questions)
4. Assignment (targets, recipients, deadlines)
5. Response (drafts, attempts, answers)
6. Notification (in-app, email)
7. Analytics (aggregates, exports)
8. Audit

## Основные потоки
- Registration → email verification → pending approval → Gorono approval → active.
- Survey draft → publish immutable version → assignment creation → notifications.
- Respondent opens assignment → saves draft (if enabled) → submits → immutable submitted response.
- Scheduler finds outstanding assignments → sends email and in-app reminders.

## Структура репозитория
```text
frontend/
backend/app/{api/v1,core,models,schemas,repositories,services,workers}/
backend/migrations/
backend/tests/
infra/{nginx,scripts,backup}/
docs/
.claude/{agents,skills}/
CLAUDE.md
docker-compose.yml
```

## Ограничения
- Frontend не является источником истины для авторизации.
- Все запросы ограничиваются правами и school scope на backend.
- Нельзя отдавать ответы сотрудникам директора/завучу даже если UI их скрывает.
- Published survey version immutable.
