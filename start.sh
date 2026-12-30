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

# Копия базы перед каждым обновлением: папка backups, хранятся пять последних.
if docker compose ps --status running --services 2>/dev/null | grep -qx db; then
  mkdir -p backups && chmod 700 backups
  file="backups/$(date +%Y-%m-%d_%H-%M-%S).sql.gz"
  if (umask 077; docker compose exec -T db pg_dump -U pcb pcb | gzip > "$file"); then
    echo "Копия базы: $file"
    ls -1t backups/*.sql.gz | tail -n +6 | while read -r old; do rm -f "$old"; done
  else
    rm -f "$file"; echo "Не удалось сохранить копию базы. Обновление остановлено."; exit 1
  fi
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
echo "Сайт:    http://localhost:3000"
echo "Админка: http://localhost:3000/admin"
echo "Первые цены появятся через 5-10 минут, полный сбор займёт несколько часов."
echo "Не выключайте компьютер и Docker, пока он идёт. Остановить: docker compose stop"
