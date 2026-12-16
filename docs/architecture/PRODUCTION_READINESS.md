# Production readiness (2026-12-15)

**Verdict: ready for a supervised pilot once the "before pilot" items are done. Not ready for
unattended, multi-customer production.**

## Verified
- Full stack builds and starts with Docker Compose; migrations run automatically.
- Main journeys pass in a real browser with no console or server errors, including a phone-width screen.
- Production mode refuses to start without secure cookies.
- A database backup restores into an empty database.
- Web server logs do not record reset or invitation tokens.
- No known dependency vulnerabilities at the time of the audit.

## Before a pilot
- [ ] TLS in front of the web container, with `real_ip` configured (see [DEPLOYMENT.md](DEPLOYMENT.md))
- [ ] New `SECRET_KEY` and database password on the server
- [ ] SMTP configured and a password reset received
- [ ] Daily backups copied off the server; one restore rehearsed there (attachments too)
- [ ] Uptime check on `/health`
- [ ] Independent frontend review
- [ ] Pilot's balances reconciled against their accounting books after first import

## Before wider rollout
- Error tracking, metrics and alerting; log rotation
- Load test with realistic volumes (none has been done)
- PostgreSQL row-level security
- Email verification at registration
- Accessibility audit
- Privacy notice covering customer data, and AI processing if enabled
- CI pipeline running the checks in CONTRIBUTING.md
