# Тестирование

## Backend
Unit tests доменных сервисов; integration tests с PostgreSQL; API tests; migration tests.

## Frontend
Component tests; E2E registration/approval/survey completion/dashboard; ru/ky; responsive UI.

## Security regression
- Pending/suspended user не имеет доступа.
- Teacher A не читает данные Teacher B.
- Director/deputy не читают ответы сотрудников.
- School A не получает данные School B.
- Нельзя повысить собственную роль.
- Anonymous response не содержит user id и join key.
- Нельзя обойти max_attempts.

## Definition of Done
Acceptance criteria выполнены; тесты проходят; lint/typecheck/build успешны; миграции проверены; docs обновлены; секреты и PII отсутствуют в коде/логах.
