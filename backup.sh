#!/usr/bin/env bash
# Копия базы в папку backups. Хранятся семь последних.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p backups && chmod 700 backups
file="backups/$(date +%Y-%m-%d_%H-%M-%S).sql.gz"
if (umask 077; docker compose exec -T db pg_dump -U pcb pcb </dev/null | gzip > "$file"); then
  echo "Копия базы: $file"
  ls -1t backups/*.sql.gz | tail -n +8 | while read -r old; do rm -f "$old"; done
else
  rm -f "$file"; echo "Не удалось сохранить копию базы."; exit 1
fi
