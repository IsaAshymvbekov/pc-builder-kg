# PC Builder KG

Сравнение цен на комплектующие в магазинах Кыргызстана и конфигуратор ПК с проверкой совместимости.

Готово ядро: каталог, сравнение цен, конфигуратор, админка. Источники — Enter.kg, G-SHOP и Delta.kg: после запуска worker сам начнёт читать каталоги. Первый обход Enter.kg займёт около часа, G-SHOP — около 1,5 часа, Delta.kg — несколько часов. Что дальше, написано в [docs/checklist.md](docs/checklist.md).

## Запуск

```bash
cp .env.example .env      # задайте POSTGRES_PASSWORD и SECRET_KEY
docker compose up -d --build
docker compose exec -it api python -m app.cli create-admin you@example.com
docker compose exec api python -m app.cli seed-demo     # необязательно: вымышленные товары для просмотра
```

Сайт: http://localhost:3000. Админка: http://localhost:3000/admin. Документация API: http://localhost:8000/docs.

Демо-данные помечены в базе, над сайтом висит предупреждение, в production они запрещены. Удалить: `docker compose exec api python -m app.cli clear-demo`.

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
