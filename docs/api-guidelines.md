# API Guidelines

- Prefix `/api/v1`, JSON, UUID, UTC ISO-8601 timestamps.
- Единый формат ошибок: `code`, `message`, `details`, `request_id`.
- Большие списки отдаются страницами: `page` с 1, `limit` до 100 (по умолчанию 20); в ответе `items`, `total`, `page`. Страница за концом списка — это последняя страница.
- Backend validation и permission checks для каждого endpoint.
- Rate limit: register, login, verify, password reset.

## Группы endpoints (предварительно)
- Auth: register, verify-email, login, refresh, logout, password/forgot, password/reset, me.
- Admin schools/users: CRUD schools, list users, approve/reject/suspend, update membership.
- Surveys: CRUD draft, publish, create version, create assignments.
- Public link, without login: get survey, submit (`/public/surveys/{code}`, ADR 0020).
- Respondent: list assignments, get assignment, save draft, submit, own response history.
- School dashboard: staff list, assignment status.
- Analytics: overview, survey aggregates, school aggregates, exports.

Не создавать endpoint для выдачи директору/завучу индивидуальных ответов сотрудников.
