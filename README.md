# CollectFlow

Know exactly where your money is stuck, why it is stuck, and who is responsible for recovering it.

Receivables, collection and invoice-dispute management for Indian distributors and manufacturers.
It works beside Tally, Zoho Books and Excel; it is not accounting software.

## Run it

Needs Docker.

    cp .env.example .env
    # set POSTGRES_PASSWORD, and SECRET_KEY (32+ random characters)
    docker compose up -d --build

Open http://localhost:8088, register, create your organisation, then import invoices from
**Invoices → Import** using the CSV template.

API documentation: http://localhost:8010/api/docs

## Develop

    docker compose up -d db redis
    cd backend  && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload --port 8010
    cd frontend && npm ci && npm run dev        # http://localhost:5180

Set `APP_BASE_URL=http://localhost:5180` for links in development. Without SMTP, emails are written to
`backend/storage/outbox/`.

Tests and checks: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Optional integrations
| Integration | Settings | Without it |
|---|---|---|
| Email | `EMAIL_BACKEND=smtp`, `SMTP_*` | password reset and invitations to existing accounts cannot be delivered |
| Gemini | `AI_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL` | reply classification is off; drafts and summaries use templates and rules |

Turning on Gemini sends the pasted customer message, invoice numbers, balances and due dates to Google.
WhatsApp is copy-and-paste only; nothing is ever sent to your customers automatically.

## Documents
[Product](docs/product/PRD.md) · [Architecture](docs/architecture/ARCHITECTURE.md) ·
[Money rules](docs/architecture/SYSTEM_DESIGN.md) · [Database](docs/database/ER_DIAGRAM.md) ·
[API](docs/api/API_CONTRACTS.md) · [Deployment](docs/architecture/DEPLOYMENT.md) ·
[Status](PROJECT_STATUS.md)
