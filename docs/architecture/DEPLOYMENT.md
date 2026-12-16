# Deployment and operations

## Single server (Docker Compose)
1. A Linux VM with Docker, 2 vCPU / 4 GB is enough for a pilot.
2. `cp .env.example .env`, then set:
   - `ENVIRONMENT=production`
   - `COOKIE_SECURE=true` (the API refuses to start in production without it)
   - `POSTGRES_PASSWORD` and `SECRET_KEY`: long random values
   - `APP_BASE_URL=https://your-domain`
   - SMTP settings with `EMAIL_BACKEND=smtp`
3. Terminate TLS in front of the `web` container (Caddy, a cloud load balancer, or nginx with
   Let's Encrypt) and forward to `WEB_PORT`. Do not expose the API, database or Redis ports.
4. `docker compose up -d --build`. Migrations run automatically before the API starts.
5. Check `https://your-domain/health`.

If TLS is terminated by a proxy in front of `web`, configure nginx `real_ip` with that proxy's
address; otherwise every user shares one address for the per-IP rate limits.

## Upgrades
    infra/backup.sh && git pull && docker compose up -d --build

## Backups
`infra/backup.sh [dir]` writes a database dump and an attachment archive, and prunes files older
than `KEEP_DAYS` (14). Schedule it daily and **copy the result off the server**:

    0 2 * * * cd /srv/collectflow && infra/backup.sh /srv/backups >> /var/log/collectflow-backup.log 2>&1

Restore with `infra/restore.sh <dump> [files]`. Rehearse a restore before relying on it.

## Logs and monitoring
- `docker compose logs -f api worker`. Logs never contain passwords, tokens or email bodies.
- Point an uptime monitor at `/health` (checks database and Redis).
- Set Docker log rotation (`max-size`) in `/etc/docker/daemon.json`.
- Not included yet: metrics, error tracking, alerting.

## Secrets
Only in `.env` on the server (mode 600). Rotating `SECRET_KEY` signs out access tokens;
users are refreshed automatically.
