#!/usr/bin/env bash
# Установка сайта на чистый сервер Ubuntu:   sudo bash server.sh
# Если рядом лежит data.sql.gz (копия базы с компьютера), данные перейдут на сервер.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app=/opt/pc-builder-kg

[ "$(id -u)" = 0 ] || { echo "Запустите так: sudo bash server.sh"; exit 1; }

if ! command -v docker >/dev/null; then
  echo "Ставим Docker."
  curl -fsSL https://get.docker.com -o /tmp/get-docker.sh && sh /tmp/get-docker.sh
fi

# Сборке сайта мало 4 ГБ памяти без подкачки.
if [ "$(awk '/MemTotal/ {print int($2/1048576)}' /proc/meminfo)" -lt 7 ] && [ -z "$(swapon --show)" ]; then
  fallocate -l 3G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi

mkdir -p "$app"
if [ -f "$here/docker-compose.yml" ]; then
  [ "$here" = "$app" ] || tar -C "$here" --exclude=node_modules --exclude=.git --exclude=.env --exclude=backups -cf - . | tar -C "$app" -xf -
else
  curl -fL https://github.com/IsaAshymvbekov/pc-builder-kg/archive/refs/heads/main.tar.gz | tar xz -C "$app" --strip-components=1
fi
cd "$app"

if [ ! -f .env ]; then
  domain="${SITE_DOMAIN:-}"
  [ -n "$domain" ] || read -r -p "Адрес сайта, например pcbuilderkg.duckdns.org: " domain
  domain="$(printf %s "$domain" | sed -e 's|^https\{0,1\}://||' -e 's|/.*$||' | tr -d '[:space:]')"
  printf %s "$domain" | grep -Eq '^[A-Za-z0-9.-]+$' || { echo "Адрес пишется латиницей, без пробелов."; exit 1; }
  if [ "$domain" != localhost ]; then
    mine="$(curl -4fsS https://api.ipify.org || true)"
    seen="$(getent ahostsv4 "$domain" | awk 'NR==1 {print $1}' || true)"
    if [ -n "$mine" ] && [ "$mine" != "$seen" ]; then
      echo "Адрес $domain ведёт на «${seen:-никуда}», а у этого сервера адрес $mine."
      echo "Укажите $mine в настройках домена, подождите пару минут и запустите снова."; exit 1
    fi
  fi
  random() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1" || true; }
  (umask 077; cat > .env <<ENV
ENVIRONMENT=production
POSTGRES_PASSWORD=$(random 32)
SECRET_KEY=$(random 64)
SITE_DOMAIN=$domain
CORS_ORIGINS=["https://$domain"]
CRAWLER_CONTACT=https://$domain/about
COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml
ENV
  )
  if [ -f "$here/data.sql.gz" ]; then
    echo "Переносим данные."
    # Недоделанный перенос не должен выдать себя за готовую установку.
    trap 'docker compose down -v >/dev/null 2>&1; rm -f .env; echo "Перенос не удался, ничего не установлено."' ERR
    docker compose up -d --wait db
    gunzip -c "$here/data.sql.gz" | docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U pcb pcb >/dev/null
    trap - ERR
  fi
fi

echo "17 4 * * * root bash $app/backup.sh >/dev/null 2>&1" > /etc/cron.d/pc-builder-kg
bash start.sh
