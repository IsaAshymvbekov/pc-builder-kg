# PC Builder KG

**Собери компьютер из того, что реально продаётся в Кыргызстане.** Сайт сравнивает цены магазинов, проверяет, что детали подходят друг к другу, и отправляет готовый заказ в магазин.

![Главная страница](docs/images/home.png)

## Что умеет

- **Подбор по бюджету.** Назовите сумму и задачу, сайт предложит до трёх сборок и объяснит выбор каждой детали. Монитор можно включить в тот же бюджет.
- **Конфигуратор.** Проверяет сокет, память, размеры, питание, разъёмы и продувку корпуса. Если магазин не указал характеристику, пишет «нет данных», а не «подходит».
- **Сравнение цен.** Один товар, цены всех магазинов рядом и история изменений.
- **Заказ.** Сборка уходит в корзину Enter.kg одной кнопкой или в WhatsApp магазина готовым списком. У каждого заказа свой номер, например `PCBG-000124`.
- **Кабинет.** Заказы и их статусы, статистика посещений и продаж, обновление цен, загрузка прайс-листов, объединение одинаковых товаров с разными названиями.

Магазины: Enter.kg, G-SHOP, Delta.kg, DNS. В каталоге больше 3000 товаров (декабрь 2026). Цены примерные, окончательную называет магазин.

![Подбор по бюджету, на вымышленных товарах](docs/images/auto-build.png)

## Автор

**Isa Ashymbekov**, Telegram [@smapex](https://t.me/smapex), WhatsApp [+996 551 80 50 30](https://wa.me/996551805030). Пишите, если нашли ошибку или хотите добавить свой магазин.

## Как запустить у себя

Нужен [Docker Desktop](https://www.docker.com/products/docker-desktop/). Откройте его, дождитесь «Engine running» и выполните:

```bash
git clone https://github.com/IsaAshymvbekov/pc-builder-kg.git
cd pc-builder-kg
bash start.sh
```

Скрипт сам создаст пароли, соберёт проект и спросит почту и пароль для кабинета. Первый запуск занимает несколько минут.

Сайт откроется на http://localhost:3000, кабинет на http://localhost:3000/admin. Чтобы не ждать настоящих цен, запустите `bash start.sh demo`: появятся вымышленные товары.

<details>
<summary>Обновление, остановка, резервная копия</summary>

| Команда | Что делает |
|---|---|
| `bash update.sh` | Скачать свежую версию и перезапустить. Данные и пароли сохранятся |
| `docker compose stop` | Остановить. Данные сохранятся |
| `docker compose logs -f worker` | Смотреть сбор цен вживую, выйти: Ctrl+C |
| `docker compose exec api python -m app.cli clear-demo` | Убрать вымышленные товары |
| `bash backup.sh` | Сохранить копию базы в папку `backups` |

Цены начнут собираться через 5 минут после запуска. Первый полный обход занимает несколько часов.

**Не удаляйте файл `.env`:** в нём пароль от базы. Без него старые данные не откроются.

</details>

<details>
<summary>Показать сайт другому человеку без сервера</summary>

```bash
docker run --rm cloudflare/cloudflared:latest tunnel --url http://host.docker.internal:3000
```

В окне появится временный адрес на `trycloudflare.com`. Он работает, пока открыто окно и включён компьютер. Адрес увидит любой, у кого есть ссылка, поэтому пароль кабинета должен быть надёжным.

</details>

## Как устроено

| Часть | На чём |
|---|---|
| Сайт | Next.js 16, React, TypeScript, Tailwind |
| Сервер | Python, FastAPI, SQLAlchemy |
| Данные | PostgreSQL, Redis |
| Сбор цен | Celery, отдельный модуль для каждого магазина, с паузами и соблюдением robots.txt |
| Проверки | 390+ автотестов сервера, тесты интерфейса, сборка в GitHub Actions |

Главное решение: **товар и предложение магазина хранятся отдельно**. Одна видеокарта есть в каталоге один раз, а цен у неё столько, сколько магазинов.

Подробнее: [архитектура](docs/architecture.md), [база данных](docs/database.md), [совместимость](docs/compatibility.md), [как подключить магазин](docs/integrations.md), [API](docs/api.md), [дизайн](docs/design.md), [сайт на сервере](docs/server.md), [план и ограничения](docs/checklist.md).

<details>
<summary>Разработка без Docker</summary>

Нужны PostgreSQL 16, Redis, Python 3.11+ и Node 22.

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
createuser -s pcb && createdb -O pcb pcb && createdb -O pcb pcb_test && psql -c "alter user pcb password 'pcb'"
alembic upgrade head && python -m app.cli seed-stores
uvicorn app.main:app --reload
celery -A app.tasks.celery_app worker -B -l info       # во втором окне

cd frontend && npm install && npm run dev
```

Проверки:

```bash
cd backend && ruff check . && pytest          # база должна называться *_test, иначе тесты откажутся запускаться
cd frontend && npm test && npm run build
python frontend/e2e/flow.py                   # сквозной сценарий, нужны демо-данные и playwright
```

</details>
