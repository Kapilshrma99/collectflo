# Contributing

Read [AGENTS.md](AGENTS.md) first.

## Workflow
1. Pick a task in `TASKS.md`; mark it `doing`.
2. Write a failing test, then the code.
3. Run the checks below; all must pass.
4. Update docs, `PROJECT_STATUS.md` and `CHANGELOG.md`.
5. Get a review from someone who did not write the change.

## Checks
    docker compose up -d db redis
    cd backend  && uv run pytest && uv run ruff check . && uv run pip-audit
    cd frontend && npm run typecheck && npm run lint && npm test && npm run build
    docker compose up -d --build && cd frontend && npx playwright install chromium && npm run test:e2e

## Database changes
    cd backend
    uv run alembic revision --autogenerate -m "describe the change"
    # read the generated file, then
    uv run alembic upgrade head

Never edit a migration that has been released. Changing the role matrix in
`app/core/permissions.py` needs a data migration (a test fails if you forget).
