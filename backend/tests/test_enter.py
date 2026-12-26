"""Markup and names as seen on enter.kg on 2026-12-26."""
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select

from app.catalog.title_facts import fix_mixed_script, mpn_from_title
from app.cli import STORES, seed_stores
from app.integrations.base import IntegrationError
from app.integrations.enter.adapter import SECTIONS, EnterAdapter, parse_section, subsections
from app.integrations.http import PoliteClient
from app.models import ProductOffer, Store
from app.services.sync import SyncService

ROBOTS = "User-agent: claudebot\nDisallow: /\n\nUser-agent: *\nCrawl-delay: 120\nDisallow: /cache/\nDisallow: /tmp/"
CARDS = [
    ("298300", "Видеокарта RTX 5060 ZOTAC GAMING GeForce RTX 5060 Twin Edge Plus 8GB GDDR7, Engine clock 2497MHz, 128Bit, 3xDP, HDMI [ZT-B50600E2-10M]", "55509"),
    ("288153", "VGA Card СOLORFUL GeForce GT 710 2GB DDR3 DVI+HDMI+VGA (GT710-2GD3-V)", "5518"),
    ("272025", "GEFORCE RTX5070 OC 12GB GDDR7 192bit 2542Mhz 3xDP HDMI GIGABYTE GV-N5070WF3OC-12GD", "94867"),
    ("205713", "NVIDIA CMP 70HX 8GB GDDR6X 256 bit 1395Mhz/19000Mhz TRIPPLE Fan [NED70HX017P2-1046A]", "48950")]


def row(pid, title, price):
    return (f'<table><tr><td width="140"><a class="product-image-link" href="/x/{pid}-detail"><img data-zoom="/images/{pid}.jpg"></a></td>'
            f'<td><div class="rows"><span class="prouct_name"><a href="/x/{pid}-detail">{title}</a></span></div><div class="rows"><table><tbody><tr>'
            f'<td><label class="pricelbl">Цена: </label><span class="price">{price} Сом</span></td><td><span class="sku"><label>Артикул: </label>'
            f'<span>{pid}</span></span></td><td><form><input type="submit" name="addtocart" value="Купить">'
            f'<input type="hidden" name="virtuemart_product_id[]" value="{pid}"></form></td></tr></tbody></table></div></td></tr></table>')


MENU = ('<a href="/processory_bishkek/processory-amd_bishkek">AMD</a><a href="/processory_bishkek/intel-i3-i5-i7_bishkek">Intel</a>'
        '<a href="/processory_bishkek/dirdesc">↓</a><a href="/processory_bishkek/abc-detail">x</a><a href="/videokarty_bishkek/dirdesc">↓</a>')


class Site:
    def __init__(self, empty=()):
        self.empty, self.hits, self.sleeps = empty, [], []

    def __call__(self, r):
        path = r.url.path
        self.hits.append(path)
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        n = sum(map(ord, path))
        body = "" if path in self.empty or path == "/processory_bishkek" else "".join(row(*c) for c in CARDS) \
            if path == "/videokarty_bishkek" else row(str(n), f"SSD Кулер MSI {n}", "100")
        return httpx.Response(200, text=MENU + body)

    def adapter(self):
        return EnterAdapter(client=PoliteClient(transport=httpx.MockTransport(self), sleep=self.sleeps.append))


def test_row():
    item = parse_section(row(*CARDS[0]), "gpu")[0]
    assert (item.external_id, item.sku, item.price, item.availability) == ("298300", "298300", "55509 Сом", "in_stock")
    assert item.url == "https://enter.kg/x/298300-detail" and item.image_url == "https://enter.kg/images/298300.jpg"
    n = EnterAdapter(client=object()).normalize_product(item)
    assert (n.brand, item.mpn, n.price_kgs) == ("Zotac", "ZT-B50600E2-10M", 55509)
    assert n.specs == dict(gpu_chip="RTX 5060", gpu_vendor="NVIDIA", vram_gb=8, memory_type="GDDR7")


def test_names():
    assert fix_mixed_script("VGA Card СOLORFUL для ПК") == "VGA Card COLORFUL для ПК"
    assert mpn_from_title(CARDS[2][1]) == "GV-N5070WF3OC-12GD"
    assert mpn_from_title("Корпус PC Cooler MA100 MESH-BLACK") is None


def test_subsections():
    assert subsections(MENU, "/processory_bishkek") == [
        "/processory_bishkek/intel-i3-i5-i7_bishkek", "/processory_bishkek/processory-amd_bishkek"]
    assert subsections(MENU, "/videokarty_bishkek") == []


def test_daily_walk(db):
    seed_stores(db)
    store = db.scalar(select(Store).where(Store.slug == "enter"))
    site = Site(empty=("/korpusa_bishkek",))
    run = SyncService(db).run(store, site.adapter())
    pages = [h for h in site.hits if h != "/robots.txt"]
    assert len(pages) == len(SECTIONS) + 2 and not [h for h in pages if "detail" in h]
    assert len([s for s in site.sleeps if s > 118]) == len(pages) - 1  # the pause the shop asked for
    names = set(db.scalars(select(ProductOffer.external_product_id)))
    assert {"298300", "288153", "272025"} <= names and "205713" not in names  # no mining card
    assert run.status == "partial" and run.errors_count == 1  # the empty section is reported, the rest is kept


def test_blank_site_is_a_failure():
    with pytest.raises(IntegrationError, match="изменился"):
        list(Site(empty=("/videokarty_bishkek",)).adapter().fetch_products())


def test_cart_link_matches_what_worked_on_the_site():
    url = EnterAdapter.cart_url([("298300", 1), ("288153", 2)])
    q = parse_qs(urlsplit(url).query)
    assert q == {"option": ["com_virtuemart"], "view": ["cart"], "task": ["add"],
                 "virtuemart_product_id[]": ["298300", "288153"], "quantity[]": ["1", "2"]}
    assert EnterAdapter.cart_url([("1&task=x", 1)]) is None and EnterAdapter.cart_url([]) is None


def test_build_carries_the_cart_link(client, db):
    seed_stores(db)
    store = db.scalar(select(Store).where(Store.slug == "enter"))
    SyncService(db).run(store, Site().adapter())
    offer = db.scalar(select(ProductOffer).where(ProductOffer.external_product_id == "298300"))
    ev = client.post("/api/v1/builds/evaluate", json={"items": [{"product_id": str(offer.product_id)}]}).json()
    assert "298300" in ev["carts"]["enter"] and ev["store_totals"][0]["cart_url"] == ev["carts"]["enter"]
    ten = client.post("/api/v1/builds/evaluate", json={
        "items": [{"product_id": str(offer.product_id), "quantity": 1}], "computers": 10}).json()
    assert parse_qs(urlsplit(ten["carts"]["enter"]).query)["quantity[]"] == ["10"]
    assert ten["total_kgs"] == ev["total_kgs"]  # the total stays the price of one computer


def test_permission_activates_an_already_seeded_store(db):
    db.add(Store(slug="enter", name="Enter.kg", status="pending_verification", status_note="ждём", integration_type="enter",
                 integration_config={}, fresh_hours=24, stale_hours=72))
    db.commit()
    seed_stores(db)
    s = db.scalar(select(Store).where(Store.slug == "enter"))
    want = next(x for x in STORES if x["slug"] == "enter")
    assert (s.status, s.status_note, s.sync_interval_minutes) == ("active", None, want["sync_interval_minutes"])
    s.status = "disabled"
    db.commit()
    seed_stores(db)  # what an administrator switched off stays off
    assert db.scalar(select(Store.status).where(Store.slug == "enter")) == "disabled"
