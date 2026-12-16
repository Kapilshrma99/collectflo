# Project status (2026-12-15)

## Phase
Phases 0–8 done. Phase 9 (production preparation) done except items that need a real server or
credentials. **Suitable for a supervised pilot after the checklist in
[PRODUCTION_READINESS.md](docs/architecture/PRODUCTION_READINESS.md).**

## Completed
Authentication and team · customers · invoices and CSV import · payments, reversals, credit note / TDS /
write-off adjustments · disputes with evidence · follow-ups and promises · dashboard · seven reports with
CSV export · in-app notifications and scheduled job · AI assistant with template fallbacks · React app for
all 20 pages · Docker Compose stack · backup and restore scripts.

## Test status
| Suite | Result |
|---|---|
| Backend (Pytest, real PostgreSQL) | 110 passed |
| Frontend (Vitest) | 20 passed |
| End to end (Playwright, Chromium, against Compose) | 2 journeys passed |
| Ruff, ESLint, TypeScript, pip-audit, npm audit | clean |

## Review status
- Backend: independent security and code review, then a re-check. All findings fixed; the second round of
  fixes has tests but was not re-reviewed.
- Frontend: **no independent review yet.** Only the API client was read and the source scanned for
  unexpected network and script use.

## Blocked on credentials
| Item | Needed |
|---|---|
| Live AI classification | Gemini API key and model; never run against the real service |
| Email delivery | SMTP account; never run against a real server |

Until SMTP is configured, password reset does not reach users, and someone who already has an account
cannot accept an invitation to a second organisation.

## Known limitations
- A person invited by two organisations at once must be re-invited by the second after accepting the first.
- Everyone with read access sees all customers (no per-salesperson visibility).
- No post-dated cheque tracking; a bounced cheque is handled by reversing the payment.
- Lists of team members are not paginated; report screens show the first 5,000 rows (CSV has all).
- CSV import expects the CollectFlow template columns; raw Tally exports need renaming.
- Not every endpoint has all three of success, permission and cross-tenant tests.
- No row-level security in PostgreSQL; isolation is enforced by scoped queries and composite keys.

## Next recommended tasks
1. Independent review of the frontend.
2. Try a real Tally export with a pilot distributor and add column mapping.
3. Configure SMTP; deploy behind TLS; rehearse a restore on the server.
4. Configure Gemini and test classification on real (consented) customer replies.
5. Accessibility audit, error tracking and uptime alerts.
