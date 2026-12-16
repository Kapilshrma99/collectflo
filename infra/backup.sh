#!/usr/bin/env bash
# Database dump plus attachment archive. Run from the repository root, e.g. daily by cron.
# Usage: infra/backup.sh [destination-dir]   (KEEP_DAYS, default 14)
set -euo pipefail
export MSYS_NO_PATHCONV=1

dest="${1:-backups}"
keep="${KEEP_DAYS:-14}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dest"
umask 077

docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$dest/db-$stamp.dump.part"
mv "$dest/db-$stamp.dump.part" "$dest/db-$stamp.dump"

docker compose exec -T api tar -C /data/storage -czf - . > "$dest/files-$stamp.tar.gz.part"
mv "$dest/files-$stamp.tar.gz.part" "$dest/files-$stamp.tar.gz"

find "$dest" -maxdepth 1 -type f \( -name 'db-*.dump' -o -name 'files-*.tar.gz' \) -mtime "+$keep" -delete
echo "Backup written to $dest ($stamp)"
