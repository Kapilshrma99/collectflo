#!/usr/bin/env bash
# Restore a backup made by backup.sh. DESTRUCTIVE: replaces the current database contents.
# Usage: infra/restore.sh db-<stamp>.dump [files-<stamp>.tar.gz]
set -euo pipefail
export MSYS_NO_PATHCONV=1

dump="${1:?database dump required}"
files="${2:-}"
read -r -p "This overwrites the current data. Type RESTORE to continue: " answer
[ "$answer" = "RESTORE" ] || exit 1

docker compose stop api worker web
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --single-transaction' < "$dump"
docker compose up -d api worker web
if [ -n "$files" ]; then
  docker compose exec -T api tar -C /data/storage -xzf - < "$files"
fi
echo "Restore complete."
