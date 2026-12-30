import io
import uuid

import pytest
from sqlalchemy import select

from app import demo
from app.models import AdminAuditLog, Product, ProductOffer, Store, User
from app.tasks.celery_app import due_stores
from tests.conftest import gpu


@pytest.fixture
def demo_client(client, db):
    demo.seed(db)
    return client


def find(client, category, text):
    items = client.get(f"/api/v1/products?category={category}&page_size=60").json()["items"]
    return next(p for p in items if text in p["name"])


def full_build(c):
    return [{"product_id": find(c, cat, name)["id"]} for cat, name in (
        ("cpu", "5 7600"), ("motherboard", "B650M"), ("ram", "2x16 6000"), ("gpu", "RTX 4060 Dual"),
        ("ssd", "1 ТБ"), ("psu", "Gold 750"), ("case", "Air Mesh"), ("cooler", "Tower 120"))]


def test_health(client):
    assert client.get("/health/ready").status_code == 200


def test_facets_and_filters(demo_client):
    c = demo_client
    f = c.get("/api/v1/categories/cpu/facets").json()
    sockets = {v["value"]: v["count"] for v in next(s for s in f["specs"] if s["key"] == "socket")["values"]}
    assert sockets == {"AM4": 2, "AM5": 3, "LGA1700": 2}
    assert c.get("/api/v1/products?category=cpu&socket=AM5&integrated_graphics=true").json()["total"] == 3
    assert c.get("/api/v1/products?category=cpu&socket=AM5&socket=AM4&cores_min=8").json()["total"] == 3
    assert c.get("/api/v1/products?category=cooler&supported_sockets=AM5").json()["total"] == 3
    assert c.get("/api/v1/products?category=gpu&length_mm_max=240").json()["total"] == 2
    prices = [float(p["best_offer"]["price_kgs"]) for p in c.get("/api/v1/products?category=gpu&sort=price_asc").json()["items"]]
    assert prices == sorted(prices)


@pytest.mark.parametrize("url,code", [
    ("/api/v1/products?category=cpu&nope=1", 422), ("/api/v1/products?category=cpu&cores_min=abc", 422),
    ("/api/v1/products?socket=AM5", 422), ("/api/v1/products?category=xxx", 404), ("/api/v1/products/none", 404),
    ("/api/v1/products?page=0", 422), ("/api/v1/products?category=cpu&cores_min=NaN", 200)])
def test_bad_requests(client, url, code):
    r = client.get(url)
    assert r.status_code == code
    if code >= 400:
        assert r.json()["error"]["message"]


def test_search_by_name_and_code(demo_client):
    r = demo_client.get("/api/v1/search?q=ryzen 7600").json()
    assert [p["name"] for p in r["items"]] == ["AMD Ryzen 5 7600"]
    assert demo_client.get("/api/v1/search?q=DEMO-0000").json()["total"] == 1
    assert demo_client.get("/api/v1/search?q=%25%25").status_code == 200


def test_build_flow(demo_client):
    c, items = demo_client, full_build(demo_client)
    ev = c.post("/api/v1/builds/evaluate", json={"items": items}).json()
    assert ev["compatibility"]["status"] == "compatible" or all(
        f["status"] != "incompatible" for f in ev["compatibility"]["findings"])
    assert float(ev["total_kgs"]) == sum(float(x["line_total_kgs"]) for x in ev["lines"]) and ev["unpriced"] == 0
    made = c.post("/api/v1/builds", json={"title": "Игровой", "items": items}).json()
    shared = c.get(f"/api/v1/builds/shared/{made['share_token']}").json()
    assert shared["title"] == "Игровой" and "edit_token" not in shared
    url, tok = f"/api/v1/builds/{made['id']}", {"X-Edit-Token": made["edit_token"]}
    assert c.get(url).status_code == 403
    assert c.put(url, json={"items": items[:2]}, headers={"X-Edit-Token": made["share_token"]}).status_code == 403
    assert len(c.put(url, json={"items": items[:2]}, headers=tok).json()["evaluation"]["lines"]) == 2
    assert c.post(f"{url}/compatibility", headers=tok).status_code == 200
    assert c.delete(url, headers=tok).status_code == 204
    assert c.get(f"/api/v1/builds/shared/{made['share_token']}").status_code == 404


def test_pinned_offer_and_lost_pin(demo_client, db):
    c, p = demo_client, find(demo_client, "cpu", "5 7600")
    offers = [o for o in c.get(f"/api/v1/products/{p['id']}/offers").json() if o["is_valid"]]
    assert len(offers) > 1
    item = {"product_id": p["id"], "offer_id": offers[-1]["id"]}
    line = c.post("/api/v1/builds/evaluate", json={"items": [item]}).json()["lines"][0]
    assert line["pinned"] and line["offer"]["id"] == offers[-1]["id"]
    db.get(ProductOffer, uuid.UUID(offers[-1]["id"])).is_hidden = True
    db.commit()
    line = c.post("/api/v1/builds/evaluate", json={"items": [item]}).json()["lines"][0]
    assert line["pin_lost"] and line["offer"]["id"] == offers[0]["id"]


def test_candidates(demo_client):
    c = demo_client
    cpu = find(c, "cpu", "5 7600")
    boards = c.get("/api/v1/products?category=motherboard").json()["items"]
    r = c.post("/api/v1/builds/candidates", json={
        "items": [{"product_id": cpu["id"]}], "category": "motherboard", "candidate_ids": [b["id"] for b in boards]}).json()
    by = {b["name"]: r[b["id"]]["status"] for b in boards}
    assert by["Ala-Too B650M WiFi"] == "compatible" and by["Kumtor B760M DDR4"] == "incompatible"


def test_two_cpus_refused(demo_client):
    a, b = find(demo_client, "cpu", "5 7600"), find(demo_client, "cpu", "5 5600")
    r = demo_client.post("/api/v1/builds/evaluate", json={"items": [{"product_id": a["id"]}, {"product_id": b["id"]}]})
    assert r.status_code == 422


def test_demo_is_isolated(demo_client, db, shop, sync):
    assert demo_client.get("/api/v1/meta").json()["demo_mode"]
    sync(shop(), [gpu(mpn="DEMO-0007", brand="Tulpar", title="Tulpar RTX 4060 Dual 8GB")])
    real = db.scalar(select(Product).where(Product.is_demo.is_(False)))
    assert real and {o.store.is_demo for o in real.offers} == {False}
    demo.clear(db)
    assert not demo_client.get("/api/v1/meta").json()["demo_mode"]


def test_admin_is_closed(client, db):
    from app.core.security import create_access_token, hash_password
    paths = [r for r in client.get("/openapi.json").json()["paths"].items() if "/admin/" in r[0]]
    assert len(paths) > 12
    for path, methods in paths:
        url = path.replace("{", "").replace("}", "")
        for m in methods:
            assert client.request(m, url).status_code == 401, (m, path)
    u = User(email="u@b.kg", password_hash=hash_password("x"), role="user")
    db.add(u)
    db.commit()
    client.cookies.set("pcb_session", create_access_token(str(u.id)))
    assert client.get("/api/v1/admin/dashboard").status_code == 403


def test_wrong_password_and_foreign_origin(admin_client):
    assert admin_client.post("/api/v1/auth/login", json={"email": "a@b.kg", "password": "no"}).status_code == 401
    r = admin_client.post("/api/v1/admin/stores", json={"slug": "xx", "name": "X"}, headers={"Origin": "https://evil"})
    assert r.status_code == 403


CSV = ("external_id,title,category,brand,mpn,price_kgs,availability,spec:length_mm\n"
       "1,MSI RTX 4060 VENTUS 2X,gpu,MSI,912-V516-012,30500,в наличии,199\n"
       "2,Palit что-то RTX 4060,gpu,Palit,,29000,в наличии,\n")


def test_admin_import_review_and_audit(admin_client, db):
    c = admin_client
    store = c.post("/api/v1/admin/stores", json={"slug": "shop-1", "name": "Shop"}).json()
    run = c.post(f"/api/v1/admin/stores/{store['id']}/import", files={"file": ("p.csv", io.BytesIO(CSV.encode()))}).json()
    assert (run["offers_created"], run["products_created"], run["sent_to_review"]) == (2, 1, 1)
    item = c.get("/api/v1/admin/products/review").json()["items"][0]
    url = f"/api/v1/admin/offers/{item['offer_id']}/resolve"
    assert c.post(url, json={"action": "create", "model": "RTX 4060 Dual"}).status_code == 204
    assert c.get("/api/v1/admin/products/review").json()["total"] == 0
    assert c.get("/api/v1/products").json()["total"] == 2
    assert c.get("/api/v1/admin/dashboard").json()["fresh"] == 2
    p = c.get("/api/v1/products?q=ventus").json()["items"][0]
    r = c.put(f"/api/v1/admin/products/{p['id']}/specs", json={"specs": {"length_mm": 200}, "source": "manufacturer"})
    assert r.json()["changed"] == ["length_mm"]
    c.post(f"/api/v1/admin/stores/{store['id']}/import", files={"file": ("p.csv", io.BytesIO(CSV.encode()))})
    specs = {s["key"]: s for s in c.get(f"/api/v1/products/{p['id']}").json()["specs"]}
    assert specs["length_mm"]["value"] == 200 and specs["length_mm"]["source"] == "manufacturer"
    actions = set(db.scalars(select(AdminAuditLog.action)))
    assert {"store.create", "store.import", "offer.create", "product.specs"} <= actions


def test_only_due_feeds_are_scheduled(db, shop, sync):
    s = shop()
    assert due_stores(db) == []  # manual: nothing to run
    s.integration_type = "feed"
    db.commit()
    assert [x.slug for x in due_stores(db)] == ["alpha"]
    sync(s, [gpu()])
    assert due_stores(db) == []
    assert db.scalar(select(Store)).last_sync_at


def test_board_cpu_list_reaches_the_verdict(admin_client, db):
    demo.seed(db)
    c = admin_client
    board, cpu = find(c, "motherboard", "B650M"), find(c, "cpu", "9700X")
    url = f"/api/v1/admin/products/{board['id']}/cpu-support"
    body = {"cpu_id": cpu["id"], "supported": True, "min_bios_version": "F7", "source_url": "https://example.com"}
    assert c.put(url, json=body).status_code == 204
    assert c.put(url, json=body | {"supported": False}).status_code == 204  # same pair: updated, not duplicated
    assert [r["supported"] for r in c.get(url).json()] == [False]
    ev = c.post("/api/v1/builds/evaluate", json={"items": [{"product_id": board["id"]}, {"product_id": cpu["id"]}]}).json()
    assert ev["compatibility"]["status"] == "incompatible"
    old_xls = c.post(f"/api/v1/admin/stores/{c.get('/api/v1/admin/stores').json()[0]['id']}/import", files={"file": ("a.xls", b"x")})
    assert old_xls.status_code == 422 and ".xlsx" in old_xls.json()["error"]["message"]
