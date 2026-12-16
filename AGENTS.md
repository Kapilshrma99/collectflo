# CollectFlow — agent guide

Read this, `PROJECT_STATUS.md`, `TASKS.md` and the doc for your area before changing anything.

## Vision

"Know exactly where your money is stuck, why it is stuck, and who is responsible for recovering it."
Receivables, collection and dispute management for Indian distributors and manufacturers.
It works beside Tally / Zoho Books / Excel. It is **not** accounting software.

## Stack

- Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (sync), Alembic, PostgreSQL 17
- Jobs: Celery + Redis
- Frontend: React, TypeScript (strict), Vite, Tailwind, React Router, TanStack Query, React Hook Form, Zod, Recharts, Lucidem
- Tests: Pytest (real PostgreSQL), Vitest + Testing Library, Playwright
- Modular monolith. No microservices.

## Layout

    backend/app/core        config, db, security, errors, responses, tenancy
    backend/app/models.py   SQLAlchemy models
    backend/app/modules/<name></name>/{router,schemas,service}.py
    backend/alembic         migrations
    backend/tests
    frontend/src/{app,components,features,lib}
    infra                   nginx, backup scripts
    docs

## Conventions

- Business rules live in `service.py`. Routers only parse, authorise and serialise.
- Every tenant query goes through `tenant_select()` / `get_owned()` in `app/core/tenancy.py`. A bare `db.get()` on a tenant model is a review failure.
- Money is `Decimal` / `NUMERIC(14,2)`; JSON carries it as a string. Never `float`.
- Money rules live only in `app/modules/ledger/`. Do not recompute balances elsewhere.
- "Today" is the organisation's local date (default `Asia/Kolkata`), never `date.today()`.
- API responses are Pydantic schemas, never ORM objects dumped directly.
- Frontend: all HTTP through `src/lib/api.ts`; shared UI in `src/components`.

## Agent responsibilities and file ownership

| Role                    | Owns                                                              |
| ----------------------- | ----------------------------------------------------------------- |
| Product Manager         | `docs/product`                                                  |
| Architect               | `docs/architecture`, `docs/decisions`, `backend/app/core`   |
| Database                | `backend/app/models.py`, `backend/alembic`, `docs/database` |
| Backend                 | `backend/app/modules`                                           |
| AI                      | `backend/app/modules/ai`                                        |
| UI/UX + Frontend        | `frontend/src`                                                  |
| QA                      | `backend/tests`, `frontend/e2e`                               |
| Security, Code Reviewer | review only; findings go back to the owner                        |
| DevOps                  | `infra`, Dockerfiles, compose                                   |
| Documentation           | root docs, `docs/api`                                           |

One owner per file area at a time. `core/`, `models/` and migrations are never edited by two agents at once.

## Security requirements

Argon2id passwords; short-lived access JWT; rotating, hashed refresh tokens in an httpOnly cookie;
permission check on every endpoint; organisation scoping on every query; no secrets in code or logs;
uploads verified by content and served only through authorised endpoints; CSV exports escaped against formula injection.

## Testing requirements

Test first for business rules. Every endpoint has a success test, a permission test and a cross-tenant test.
Tests run against PostgreSQL, not SQLite.

## Definition of Done

Requirement documented · backend · frontend · migration · validation · authorisation · tests pass ·
errors handled · docs updated · reviewed. A screen that merely looks finished is not done.
