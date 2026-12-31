#!/usr/bin/env bash
# Запуск всего проекта одной командой: ./start.sh   (demo — добавить вымышленные товары)
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v docker >/dev/null; then
  echo "Нужен Docker Desktop: https://www.docker.com/products/docker-desktop/"; exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker установлен, но не запущен. Откройте приложение Docker Desktop и повторите."; exit 1
fi

if [ ! -f .env ]; then
  random() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1" || true; }
  umask 077
  sed -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(random 32)|" \
      -e "s|^SECRET_KEY=.*|SECRET_KEY=$(random 64)|" .env.example > .env
  echo "Создан файл .env со случайными паролями."
fi

# Копия базы перед каждым обновлением: папка backups.
if docker compose ps --status running --services 2>/dev/null | grep -qx db; then
  bash backup.sh || { echo "Обновление остановлено."; exit 1; }
fi

echo "Собираем и запускаем. Первый раз это несколько минут."
docker compose up -d --build --wait --wait-timeout 600

if ! docker compose exec -T api python -m app.cli has-admin; then
  echo; echo "Создадим вход в админку."
  read -r -p "Ваша почта: " email
  docker compose exec api python -m app.cli create-admin "$email"
fi
if [ "${1:-}" = "demo" ]; then docker compose exec -T api python -m app.cli seed-demo; fi

echo
docker compose logs --no-log-prefix migrate 2>/dev/null | grep "Порядок в каталоге" | tail -1 || true
domain="$(sed -n 's/^SITE_DOMAIN=//p' .env)"
site="${domain:+https://$domain}"; site="${site:-http://localhost:3000}"
echo "Сайт:    $site"
echo "Кабинет: $site/admin"
echo "Первые цены появятся через 5-10 минут, полный сбор займёт несколько часов."
[ -n "$domain" ] || echo "Не выключайте компьютер и Docker, пока он идёт. Остановить: docker compose stop"
