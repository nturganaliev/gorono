# Платформа Гороно

Платформа для создания, назначения, прохождения и анализа опросов школ.

## Согласованные требования
- Гороно управляет школами и пользовательскими аккаунтами.
- Самостоятельная регистрация по email с подтверждением и последующим одобрением Гороно.
- Директор видит сотрудников своей школы и статусы прохождения, но не ответы.
- Завуч видит всех преподавателей своей школы и статусы, но не ответы.
- Преподаватель видит только собственные назначения и ответы.
- Опросы назначаются по школам, ролям, конкретным пользователям и их комбинациям.
- Анонимность настраивается для каждого опроса.
- Правило повторного прохождения задаёт Гороно.
- Напоминания: email и внутренние уведомления.
- Опубликованные опросы изменяются через новые версии.
- Интерфейс: русский и кыргызский.
- Размещение: собственный сервер, Docker Compose.
- Разработка: Claude Code.

## Предлагаемый стек (пока не окончательно утверждён)
Next.js + TypeScript, FastAPI + Python, PostgreSQL, SQLAlchemy, Alembic, Redis + Celery, Nginx, Docker Compose.

## Старт
1. Прочитать `CLAUDE.md`.
2. Прочитать `docs/requirements.md`, `docs/architecture.md`.
3. Проверить `docs/open-decisions.md`.
4. Начать с `docs/implementation-roadmap.md`.

## Запуск для разработки
Нужны Docker с Compose, Python 3.13 и Node.js 24.

1. Скопировать `.env.example` в `.env` и заменить значения `CHANGE_ME_*`. Пароль в `POSTGRES_PASSWORD` и `DATABASE_URL` должен совпадать.
2. `docker compose up -d --build --wait`
3. Создать первого администратора Гороно (пароль спросит команда):

```
docker compose exec backend python -m app.cli create-admin --email EMAIL --last-name ФАМИЛИЯ --first-name ИМЯ
```

Команда работает, только пока администратора нет. Остальным роль выдаёт администратор в интерфейсе. При первом входе администратор подключает приложение для кодов на телефоне (второй шаг входа).

| Адрес | Что |
|---|---|
| http://localhost:3000 | Интерфейс (`/ru`, `/ky`) |
| http://localhost:8025 | Почта разработки: сюда приходят все письма |
| http://localhost:8000/api/v1/docs | Документация API (выключена в production) |
| http://localhost:8000/api/v1/health/ready | Готовность API, PostgreSQL и Redis |

`docker compose watch` пересобирает образы при изменении кода.

## Проверки
Backend, из `backend/` (сначала `pip install uv` и `uv sync`):

```
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -m "not integration"
uv run pytest
```

Полный `pytest` требует `TEST_DATABASE_URL` и `TEST_REDIS_URL`. Тесты создают и удаляют собственную временную базу, поэтому пользователю БД нужно право CREATEDB.

Frontend, из `frontend/` (сначала `npm ci`):

```
npm run lint
npm run typecheck
npm test
npm run build
```

Production, с нуля и до восстановления из копии: `bash deploy/test.sh`.

Новая миграция: `uv run alembic revision --autogenerate -m "описание"` (нужны `DATABASE_URL`, `REDIS_URL` и `JWT_SECRET`).

## Состояние
Готовы Phase 1–7: регистрация и одобрение, школы, роли, журнал действий, конструктор опросов, назначение и прохождение, статусы для директоров и завучей, уведомления и напоминания, результаты и выгрузки, production-установка с HTTPS, резервными копиями и наблюдением. Для запуска нужны сервер, домен и почта: см. `docs/runbook.md`.
