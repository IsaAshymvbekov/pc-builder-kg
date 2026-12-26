from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.catalog import identity as idn
from app.catalog.registry import SPEC_INDEX, normalize_value
from app.cli import seed_stores
from app.integrations.base import AccessNotPermitted, IntegrationError, IntegrationPending, ListingError, parse_money
from app.integrations.feed.adapter import FeedAdapter
from app.integrations.http import PoliteClient
from app.integrations.registry import ADAPTERS, build_adapter
from app.models import ProductOffer, Store
from app.services.sync import SyncService

YML = """<?xml version="1.0" encoding="UTF-8"?><yml_catalog><shop><categories>
<category id="1">Комплектующие</category><category id="2" parentId="1">Видеокарты</category>
<category id="3" parentId="2">NVIDIA</category><category id="9">Чайники</category></categories><offers>
<offer id="a1" available="true"><name>MSI RTX 4060 VENTUS 2X</name><vendor>MSI</vendor>
<vendorCode>912-V516-012</vendorCode><price>30500</price><currencyId>KGS</currencyId><categoryId>3</categoryId>
<url>https://shop.kg/a1</url><param name="Длина" unit="мм">199</param></offer>
<offer id="a2" available="true"><name>Чайник</name><price>900</price><currencyId>KGS</currencyId>
<categoryId>9</categoryId></offer>
<offer id="a3"><name>MSI X</name><price>350</price><currencyId>USD</currencyId><categoryId>2</categoryId>
<url>javascript:alert(1)</url></offer></offers></shop></yml_catalog>"""


@pytest.mark.parametrize("raw,want", [
    ("12 500 сом", "12500.00"), ("12\u00a0500,50", "12500.50"), ("12,500", "12500.00"), ("12.500", "12500.00"),
    ("1.234.567", "1234567.00"), ("12,500.75", "12500.75"), ("999.9", "999.90")])
def test_money(raw, want):
    assert parse_money(raw) == Decimal(want)


@pytest.mark.parametrize("raw", ["звоните", "-5", "nan", "1e20"])
def test_bad_money(raw):
    with pytest.raises(ListingError):
        parse_money(raw)


@pytest.mark.parametrize("cat,key,raw,want", [
    ("cpu", "socket", "Socket AM5", "AM5"), ("cpu", "socket", "LGA 1700", "LGA1700"), ("cpu", "socket", "1700", "LGA1700"),
    ("motherboard", "form_factor", "microATX", "Micro-ATX"), ("motherboard", "chipset", "AMD B650E", "B650E"),
    ("ssd", "capacity_gb", "2 ТБ", 2000), ("ssd", "interface", "PCIe 4.0 x4 NVMe", "NVMe"),
    ("case", "motherboard_form_factors", "ATX / mATX", ["ATX", "Micro-ATX"]), ("cpu", "boxed_cooler", "нет", False),
    ("gpu", "gpu_chip", "Arc B580", "Arc B580"), ("gpu", "memory_type", "GDDR6X", "GDDR6X"),
    ("ssd", "read_speed", "7 450 МБ/с", 7450)])
def test_spec_normalisation(cat, key, raw, want):
    assert normalize_value(SPEC_INDEX[cat][key], raw) == want


@pytest.mark.parametrize("model,series", [
    ("Ryzen 5 7600", "Ryzen 7000"), ("Core i5-12400F", "Core 12"), ("Core i5-9400F", "Core 9"),
    ("Core Ultra 5 245K", "Core Ultra 200"), ("Ryzen 5 5600G", "Ryzen 5000"), ("Xeon E5-2680", None)])
def test_cpu_series(model, series):
    assert idn.cpu_series(model) == series


def test_gtin_check_digit():
    assert idn.normalize_gtin("4719072981235") is None or len(idn.normalize_gtin("4719072981235")) == 14
    assert idn.normalize_gtin("4006381333931") == "04006381333931"
    assert idn.normalize_gtin("4006381333932") is None
    assert idn.normalize_gtin("12345") is None


def test_board_partner_beats_chip_vendor():
    assert idn.detect_brand("Видеокарта NVIDIA GeForce RTX 4060 от Palit") == "Palit"


def test_yml_feed_end_to_end(db):
    """Requirement 3: a brand new shop is connected by configuration only."""
    store = Store(slug="new-shop", name="New", status="active", integration_type="feed", integration_config={},
                  fresh_hours=6, stale_hours=24)
    db.add(store)
    db.commit()
    adapter = FeedAdapter({"format": "yml", "param_map": {"Длина": "length_mm"}}, content=YML.encode())
    run = SyncService(db).run(store, adapter)
    offer = db.scalar(select(ProductOffer))
    assert run.products_found == 2 and run.errors_count == 1  # kettle skipped, USD refused
    assert {x.key: x.value for x in offer.product.specs}["length_mm"] == 199 and offer.product_url == "https://shop.kg/a1"


def test_csv_with_cp1251_and_semicolons():
    text = "external_id;title;category;price_kgs;url;spec:socket\n1;Процессор AMD Ryzen 5 7600;cpu;17 900;javascript:x;AM5\n;;;;;\n"
    a = FeedAdapter(content=text.encode("cp1251"))
    good, bad = list(a.fetch_products())
    n = a.normalize_product(good)
    assert (n.brand, n.model, n.specs["socket"], n.raw.url) == ("AMD", "Ryzen 5 7600", "AM5", None)
    assert isinstance(bad, ListingError)


def test_csv_without_columns():
    with pytest.raises(IntegrationError, match="заголовков"):
        list(FeedAdapter(content=b"external_id,title\n1,x").fetch_products())


def test_xml_bomb_refused():
    bomb = '<!DOCTYPE x [<!ENTITY a "aa"><!ENTITY b "&a;&a;">]><x>&b;</x>'
    with pytest.raises(IntegrationError):
        list(FeedAdapter({"format": "yml"}, content=bomb.encode()).fetch_products())


def _client(handler, sleeps=None):
    return PoliteClient(transport=httpx.MockTransport(handler), sleep=(sleeps if sleeps is not None else []).append)


def test_robots_disallow_and_delay():
    sleeps = []
    def handler(r):
        if r.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nCrawl-delay: 120\nDisallow: /admin/")
        return httpx.Response(200, text="ok")
    c = _client(handler, sleeps)
    c.get("https://s.kg/a")
    c.get("https://s.kg/b")
    assert sleeps and sleeps[-1] > 118
    with pytest.raises(AccessNotPermitted):
        c.get("https://s.kg/admin/x")


def test_unreadable_robots_means_no():
    with pytest.raises(AccessNotPermitted):
        _client(lambda r: httpx.Response(500)).get("https://s.kg/a")


def test_retry_then_give_up_and_403_is_final():
    calls = []
    def handler(r):
        if r.url.path == "/robots.txt":
            return httpx.Response(404)
        calls.append(1)
        return httpx.Response(403 if r.url.path == "/closed" else 503)
    with pytest.raises(IntegrationError):
        _client(handler).get("https://s.kg/a")
    assert len(calls) == 4
    with pytest.raises(AccessNotPermitted):
        _client(handler).get("https://s.kg/closed")
    assert len(calls) == 5


def test_pending_stores_never_pretend(db):
    seed_stores(db)
    for store in db.scalars(select(Store).where(Store.status == "pending_verification")):
        assert store.status == "pending_verification" and store.status_note
        adapter = build_adapter(store.integration_type)
        assert not adapter.health_check().ok
        with pytest.raises(IntegrationPending):
            adapter.fetch_products()
    assert {"feed", "manual", "enter"} <= set(ADAPTERS)


def test_core_does_not_know_any_shop():
    """Requirement 3, enforced: a shop's name may appear only in integrations and the seed command."""
    import pathlib
    root = pathlib.Path(__file__).parents[1] / "app"
    offenders = [str(f) for f in root.rglob("*.py") if "integrations" not in f.parts and f.name != "cli.py"
                 and any(w in f.read_text().lower() for w in ("enter.kg", "kivano", "itline", "gshop", "g-shop", "delta.kg"))]
    assert not offenders
