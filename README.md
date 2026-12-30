# PC Builder KG

Сравнение цен на комплектующие в магазинах Кыргызстана и конфигуратор ПК с проверкой совместимости.

Готово ядро: каталог, сравнение цен, подбор ПК по бюджету, конфигуратор, админка. Источники — Enter.kg, G-SHOP и Delta.kg: после запуска worker сам начнёт читать каталоги. Первый обход Enter.kg займёт около часа, G-SHOP — около 1,5 часа, Delta.kg — несколько часов. Что дальше, написано в [docs/checklist.md](docs/checklist.md).

## Запуск

1. Установите [Docker Desktop](https://www.docker.com/products/docker-desktop/), откройте его и дождитесь надписи «Engine running».
2. В папке проекта выполните:

```bash
bash start.sh
```

Скрипт сам создаст пароли, соберёт проект, спросит почту и пароль для админки. Первый запуск занимает несколько минут.

| Что | Где |
|---|---|
| Сайт | http://localhost:3000 |
| Админка | http://localhost:3000/admin |
| Документация API | http://localhost:8000/docs |

Цены начнут собираться сами через 5 минут. Полный сбор: Enter.kg около часа, G-SHOP около 1,5 часа, Delta.kg несколько часов. Ход виден в админке, раздел «Обновления».

| Команда | Что делает |
|---|---|
| `docker compose stop` | Остановить. Данные сохранятся |
| `bash update.sh` | Скачать свежую версию с GitHub и перезапустить. Данные и пароли сохранятся |
| `bash start.sh` | Запустить снова или обновить после замены кода |
| `docker compose logs -f worker` | Смотреть сбор цен вживую, выйти: Ctrl+C |
| `bash start.sh demo` | Добавить вымышленные товары, чтобы посмотреть сайт сразу |
| `docker compose exec api python -m app.cli clear-demo` | Убрать вымышленные товары |
| `docker compose exec db pg_dump -U pcb pcb > backup.sql` | Сохранить копию базы |

**Обновляя код, не удаляйте файл `.env`:** в нём пароль от базы. Без него новая версия не откроет старые данные.

## Разработка без Docker

Нужны PostgreSQL 16, Redis, Python 3.11+ и Node 22.

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
createuser -s pcb && createdb -O pcb pcb && createdb -O pcb pcb_test && psql -c "alter user pcb password 'pcb'"
alembic upgrade head && python -m app.cli seed-stores
uvicorn app.main:app --reload
celery -A app.tasks.celery_app worker -B -l info       # во втором окне

cd frontend && npm install && npm run dev
```

## Проверки

```bash
cd backend && ruff check . && pytest          # база должна называться *_test, иначе тесты откажутся запускаться
cd frontend && npm test && npm run build
python frontend/e2e/flow.py                   # сквозной сценарий в браузере, нужны демо-данные и playwright
```

## Документация

- [Архитектура](docs/architecture.md)
- [База данных](docs/database.md): чем товар отличается от предложения
- [Совместимость](docs/compatibility.md)
- [Магазины](docs/integrations.md): как подключить новый
- [API](docs/api.md)
- [Дизайн](docs/design.md)
- [План, риски и ограничения](docs/checklist.md)
