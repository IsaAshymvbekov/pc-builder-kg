from decimal import Decimal

import pytest

from app.models import Order, Product
from app.services.tidy import tidy
from tests.conftest import gpu


@pytest.fixture
def sold(db, shop, sync):
    a, b = shop("alpha", commission_percent=2), shop("beta")
    sync(a, [gpu(price="80000")])
    sync(b, [gpu(price="79000")])
    return db.query(Product).one()


def send(client, product, store="alpha", offer=None, **kw):
    offer = offer or next(o["id"] for o in client.get(f"/api/v1/products/{product.id}/offers").json() if o["store_slug"] == store)
    return client.post("/api/v1/orders", json={"store_slug": store, "channel": "whatsapp", "items": [{"product_id": str(product.id), "quantity": 1, "offer_id": offer}], **kw})


def test_order_gets_a_number_and_our_price(client, sold, db):
    first, second = send(client, sold), send(client, sold, computers=3, total_kgs="1")
    assert first.status_code == 201 and first.json()["code"].startswith("PCBG-") and len(first.json()["code"]) == 11
    assert int(second.json()["code"][5:]) == int(first.json()["code"][5:]) + 1
    assert Decimal(second.json()["total_kgs"]) == 240000
    o = db.query(Order).order_by(Order.number).first()
    assert o.status == "sent" and o.commission_percent == 2 and o.lines[0]["price_kgs"] == "80000.00"


def test_order_without_parts_from_the_shop_is_refused(client, sold, shop):
    shop("gamma")
    assert send(client, sold, "gamma", offer="00000000-0000-0000-0000-000000000000").status_code == 422
    assert send(client, sold, "nobody", offer="00000000-0000-0000-0000-000000000000").status_code == 404


def test_only_a_paid_order_earns_and_the_rate_is_the_one_agreed_then(admin_client, sold, db):
    send(admin_client, sold)
    order = admin_client.get("/api/v1/admin/orders").json()["items"][0]
    url = f"/api/v1/admin/orders/{order['id']}"
    assert Decimal(order["commission_kgs"]) == 0
    assert admin_client.patch(url, json={"status": "paid"}).status_code == 422
    store = next(s for s in admin_client.get("/api/v1/admin/stores").json() if s["slug"] == "alpha")
    assert admin_client.patch(f"/api/v1/admin/stores/{store['id']}", json={"commission_percent": "3.5"}).status_code == 200
    paid = admin_client.patch(url, json={"status": "paid", "paid_kgs": "80000"}).json()
    assert Decimal(paid["commission_kgs"]) == 1600
    stats = admin_client.get("/api/v1/admin/stats").json()
    assert (stats["orders"], stats["paid"], Decimal(stats["commission_kgs"])) == (1, 1, 1600)
    assert stats["days"][-1]["orders"] == 1 and len(stats["days"]) == 30 and stats["ordered"][0]["count"] == 1
    back = admin_client.patch(url, json={"status": "returned"}).json()
    assert Decimal(back["commission_kgs"]) == 0
    assert Decimal(admin_client.get("/api/v1/admin/stats").json()["paid_kgs"]) == 0


def test_find_by_number_and_export(admin_client, sold, db):
    code = send(admin_client, sold).json()["code"]
    send(admin_client, sold)
    assert [o["code"] for o in admin_client.get("/api/v1/admin/orders", params={"q": code}).json()["items"]] == [code]
    assert admin_client.get("/api/v1/admin/orders", params={"status": "paid"}).json()["total"] == 0
    order = admin_client.get("/api/v1/admin/orders").json()["items"][0]
    admin_client.patch(f"/api/v1/admin/orders/{order['id']}", json={"status": "received", "note": "=HYPERLINK(1)"})
    sheet = admin_client.get("/api/v1/admin/orders.csv").text
    assert code in sheet and "Получен" in sheet and "'=HYPERLINK(1)" in sheet and ",=HYPER" not in sheet


def test_counters_know_nothing_but_the_total(client, sold, db):
    for _ in range(3):
        assert client.post("/api/v1/events", json={"event": "visit"}).status_code == 204
    for slug in (sold.slug, "no-such-product"):
        client.post("/api/v1/events", json={"event": "product", "slug": slug})
    assert client.post("/api/v1/events", json={"event": "anything"}).status_code == 422
    from app.services.orders import StatsService
    s = StatsService(db).stats(7)
    assert s.visits == 3 and s.days[-1].visits == 3 and [(p.name, p.count) for p in s.viewed] == [(sold.name, 1)]


@pytest.mark.parametrize("path", ["orders", "orders.csv", "stats"])
def test_strangers_see_nothing(client, path):
    assert client.get(f"/api/v1/admin/{path}").status_code == 401


def test_order_survives_tidying(client, sold, db):
    send(client, sold)
    tidy(db)
    assert db.query(Order).one().lines[0]["name"]


def test_every_open_shop_can_receive_an_order_and_an_update_fills_the_gap(db):
    from app.cli import seed_stores
    from app.models import Store
    seed_stores(db)
    dns = db.query(Store).filter_by(slug="dns").one()
    assert all(s.whatsapp for s in db.query(Store).filter_by(status="active"))
    dns.whatsapp = None  # an installation made before the number was known
    db.commit()
    seed_stores(db)
    assert dns.whatsapp == "996703556606"
