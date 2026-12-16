# Changelog

## 0.1.0 — 2026-12-15 (unreleased)
### Added
- Organisations, roles, invitations, sign-in with rotating refresh tokens.
- Customers, invoices, CSV import with preview and opening balances.
- Payments with allocation, reversal and duplicate protection; credit note, TDS and write-off adjustments.
- Disputes with partial amounts, evidence and comments; follow-ups; payment promises.
- Dashboard, seven reports with CSV export, notifications, scheduled maintenance.
- AI reply classification and message drafts with human confirmation (Gemini adapter).
- React web app, Docker Compose deployment, backup and restore scripts.

### Security (found in review, fixed before release)
- Re-inviting a pending owner could hand their account to an admin.
- An address claimed in advance could later gain access to another organisation.
- Resolving a dispute twice could book two credit notes.
- Also: report and draft totals on long lists, a payment/follow-up deadlock, session survival across
  password reset, and promise and recovery figures.
