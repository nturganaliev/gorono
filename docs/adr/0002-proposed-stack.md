# ADR 0002: Стек и версии

- Status: Accepted (2026-12-23, D-07)
- Date: 2026-12-23

## Context
Phase 1 требует конкретных версий. Стек проверен сборкой и тестами Phase 1, затем подтверждён.

## Decision
| Слой | Версия | Где зафиксирована |
|---|---|---|
| Python | 3.13 | `backend/Dockerfile`, `backend/pyproject.toml` |
| FastAPI, SQLAlchemy, Alembic, Celery | 0.168, 2.1, 1.20, 5.7 | `backend/uv.lock` |
| Node.js | 24 LTS | `frontend/Dockerfile`, `package.json` |
| Next.js, React, TypeScript | 16.5, 19.3, 6.0 | `frontend/package-lock.json` |
| Локализация | next-intl 4 | `frontend/package-lock.json` |
| PostgreSQL | 16.16 | `docker-compose.yml`, CI |
| Redis | 7.4 | `docker-compose.yml`, CI |

- SQLAlchemy используется синхронно: проще транзакции, один драйвер (psycopg) для API, worker и миграций.
- Redis — только broker; результаты задач в нём не хранятся.

## Consequences
- TypeScript 7 не используется: `eslint-config-next` 16.5 требует `<6.1`.
- ESLint остаётся на версии 9, хотя она снята с поддержки: `eslint-plugin-react` ещё не поддерживает 10. Это dev-зависимость; обновить, когда появится поддержка.
- Nginx добавляется в Phase 7; ресурсы сервера (D-09) пока не оценены.
