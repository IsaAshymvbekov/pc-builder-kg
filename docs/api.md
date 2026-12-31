# API

Полное описание: `http://localhost:8000/docs` (в production отключено). Все адреса начинаются с `/api/v1`.

| Метод | Адрес | Назначение |
|---|---|---|
| GET | `/meta`, `/categories`, `/stores` | Справочники |
| GET | `/categories/{slug}/facets` | Значения фильтров |
| GET | `/products` | Каталог. `category, brand, q, price_min, price_max, available, sort (по умолчанию `top` — сначала мощные), page` и характеристики: `socket=AM5`, `cores_min=6` |
| GET | `/search?q=` | Быстрый поиск |
| GET | `/products/{id или slug}` и `/offers`, `/price-history` | Товар |
| POST | `/builds/evaluate` | Цены и совместимость без сохранения |
| POST | `/builds/candidates` | Подойдёт ли каждый товар к сборке |
| POST | `/auto-build/generate` | Подбор по бюджету: `budget_kgs, purpose, resolution, cpu_brand, gpu_brand, upgradable, used, store_slug`. До трёх планов, либо `problem` и `closest` |
| GET | `/auto-build/showcase` | Главная: самые мощные сборки, видеокарты и процессоры из наличия |
| POST | `/builds` | Сохранить. `edit_token` возвращается один раз |
| GET | `/builds/shared/{share_token}` | Открыть по ссылке |
| GET, PUT, DELETE | `/builds/{id}` | Нужен заголовок `X-Edit-Token` |
| POST | `/auth/login`, `/auth/logout` | Cookie `HttpOnly` |
| | `/admin/*` | Роли `admin` и `editor`. Магазины и объединение меняет только `admin` |

Ошибка всегда имеет вид `{"error": {"code": "...", "message": "...", "details": {}}}`. Деньги передаются строкой: `"31500.00"`.

## Заказы и статистика

| Запрос | Что делает |
|---|---|
| `POST /orders` | Номер заказа для одного магазина. Цены сервер берёт сам, из браузера их не принимает |
| `POST /events` | Плюс один к дневному счётчику: `visit`, `start`, `auto`, `product` |
| `GET /admin/orders`, `PATCH /admin/orders/{id}` | Список и смена статуса. Для `paid` нужна оплаченная сумма |
| `GET /admin/orders.csv` | Таблица для сверки с магазином |
| `GET /admin/stats?days=30` | Посещения, заказы, продажи, комиссия |

Комиссия считается только с оплаченного заказа, по ставке, которая действовала в день заказа.
