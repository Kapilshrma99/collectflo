# Architecture

    Browser ── Nginx ──┬── static React build
                       └── /api ── FastAPI ── PostgreSQL
                                      │
                                    Redis ── Celery worker + beat

One origin, so no CORS in production.

## Backend layers
`router` (HTTP, permission) → `service` (rules, transaction) → `models`.
Modules: auth, organizations, users, customers, invoices, imports, payments, ledger,
disputes, followups, promises, dashboard, reports, notifications, ai, activity.

## Tenancy
Shared schema. Each tenant table has `organization_id`. Parents expose `UNIQUE (organization_id, id)`
and children reference them with composite foreign keys, so the database rejects cross-organisation links.
The request names its organisation in `X-Organization-Id`; the server checks an active membership.
A record belonging to another organisation returns **404**, not 403, so ids leak nothing.

## Authentication
- Access token: JWT (HS256), 15 minutes, kept in browser memory only.
- Refresh token: random 256-bit, stored as SHA-256 hash, rotated on every use. Reuse of a rotated
  token revokes the whole family.
- Cookie: `httpOnly`, `SameSite=Strict`, path `/api/v1/auth`, `Secure` in production.
- CSRF: the only cookie-authenticated endpoints (refresh, logout) also require `X-CollectFlow-Client`.
- Passwords: Argon2id. Login and reset are rate limited.

## Adapters (pending credentials)
Email (`EMAIL_BACKEND=console|smtp`) and AI (`AI_PROVIDER=disabled|gemini|fake`).
WhatsApp is a copyable draft; nothing is sent automatically.

## Background work
Celery beat, hourly: mark missed promises, raise overdue / upcoming follow-up notifications.
Jobs are idempotent (notifications carry a dedupe key).
