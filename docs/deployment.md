# Self-hosted deployment

## Схема
Internet/LAN → Firewall → Nginx TLS → Next.js/FastAPI → PostgreSQL/Redis; worker выполняет фоновые задачи и запускает расписание напоминаний.

Текущий `docker-compose.yml` запускает весь стек для разработки (db, redis, migrate, backend, worker, frontend) с портами только на 127.0.0.1. Это не production deployment: нет Nginx/TLS, backup и мониторинга.

## Production checklist
- Поддерживаемый Linux server, Docker Engine + Compose.
- DNS и TLS.
- DB/Redis доступны только внутренней сети.
- Persistent volumes.
- Секреты через защищённое хранилище/env.
- Backup на отдельное хранилище.
- Проверка восстановления.
- Логи с ротацией, healthchecks, monitoring.
- Непривилегированные контейнеры и фиксированные image tags.

## Требования приложения к Nginx
- Frontend и API — на одном сайте (например, `gorono.example` и `api.gorono.example`): cookie входа имеет `SameSite=Strict`.
- `APP_BASE_URL` начинается с `https://`, иначе cookie не получит `Secure`.
- Передавать реальный IP клиента и доверять ему в uvicorn (`--forwarded-allow-ips`): без этого лимиты запросов по IP общие для всех.
- Не писать query string в access log: в поиске пользователей там ФИО и email.

## Release
1. Backup и проверка.
2. Pull immutable release tags.
3. Alembic migration.
4. Deploy.
5. Health checks + smoke tests.
6. Rollback по проверенной процедуре.

RPO/RTO, ресурсы сервера и retention policy должны быть согласованы до production.
