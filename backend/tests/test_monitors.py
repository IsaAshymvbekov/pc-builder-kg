"""Monitors: read from names, joined across shops, kept out of the PC checks, and bought from the same budget."""
from decimal import Decimal

import pytest

from app.catalog.sameness import display_model, essence, same
from app.catalog.title_facts import facts_from_title, guess_category
from app.integrations.base import RawListing
from app.models import Product
from app.services.auto_build import clear_cache
from tests.test_auto_build import URL, market, names, stock  # noqa: F401


def screen(eid, title, price, **specs):
    return RawListing(external_id=eid, title=title, price=str(price), category="monitor", availability="in_stock", url="https://shop.kg/m", specs={k: str(v) for k, v in specs.items()})


FULL_HD = [screen("m1", '23.8" Монитор AOC 24B36H черный', 7799, diagonal=23.8, resolution="1920x1080", refresh_rate=120, panel="IPS"),
           screen("m2", '23.8" Монитор MSI G244F черный', 14000, diagonal=23.8, resolution="1920x1080", refresh_rate=180, panel="Fast IPS"),
           screen("m3", '18.5" Монитор Dahua LM18 черный', 4000, diagonal=18.5, resolution="1366x768", refresh_rate=75, panel="TN"),
           screen("m4", '23.8" Монитор Philips 241V черный', 5000, diagonal=23.8, resolution="1920x1080")]


def test_facts_from_a_name():
    got = facts_from_title("monitor", 'Монитор 23.8" Uniview MW-LC24-B4 (1920x1080, IPS, 8ms, 100Hz, 250cd/m², HDMI/VGA)')
    assert got == {"diagonal": "23.8", "resolution": "1920x1080", "panel": "IPS", "refresh_rate": "100"}
    assert facts_from_title("monitor", "Xiaomi Redmi Monitor 27-inch")["diagonal"] == "27"
    assert guess_category("Кронштейн для монитора") is None and guess_category("Монитор MSI MP245V HDMI") == "monitor"


@pytest.mark.parametrize("raw", ['23.8" Монитор 24B36H черный', 'Монитор 23.8" 24B36H черный', "24B36H черный"])
def test_readable_name(raw):
    assert display_model("monitor", raw, {}) == "24B36H, чёрный"


def test_one_monitor_in_two_shops_but_not_two_sizes():
    a = essence("monitor", "AOC", '23.8" Монитор AOC 24B36H черный', {"diagonal": 23.8, "resolution": "1920×1080"})
    b = essence("monitor", "AOC", "AOC 24B36H, чёрный", {"diagonal": 24, "resolution": "1920×1080", "refresh_rate": 120})
    assert same(a, b)
    small = essence("monitor", "Xiaomi", 'Xiaomi Redmi Monitor 23.8"', {"diagonal": 23.8})
    large = essence("monitor", "Xiaomi", 'Xiaomi Redmi Monitor 27"', {"diagonal": 27})
    assert not same(small, large) and not same(small, essence("monitor", "Xiaomi", "Xiaomi Redmi Monitor", {}))


@pytest.fixture
def desk(market, shop, sync):  # noqa: F811
    sync(shop("screens", integration_config={"trusted_names": True}), FULL_HD)
    clear_cache()
    return market


def ask(client, budget, **kw):
    return client.post(URL, json={"budget_kgs": budget, **kw}).json()


def test_monitor_is_paid_from_the_same_budget(desk):
    plain, both = ask(desk, 130000), ask(desk, 130000, monitor=True)
    assert all("monitor" not in names(p) for p in plain["plans"]) and both["plans"]
    for p in both["plans"]:
        lines = p["evaluation"]["lines"]
        assert "G244F" in names(p)["monitor"]  # the smoother one, because it costs a small part of the budget
        assert Decimal(p["evaluation"]["total_kgs"]) == sum(Decimal(x["line_total_kgs"]) for x in lines) <= 130000
        assert "180 Гц" in p["parts"][-1]["reason"]
    assert Decimal(both["plans"][0]["evaluation"]["total_kgs"]) <= 130000 * Decimal("0.75")


def test_office_gets_the_cheapest_known_monitor(desk):
    plan = ask(desk, 90000, purpose="office", monitor=True)["plans"][0]
    assert "24B36H" in names(plan)["monitor"]  # not the smaller one, nor the one with an unknown refresh rate


def test_no_suitable_monitor_is_said_aloud(desk):
    out = ask(desk, 130000, monitor=True, resolution="4k")
    assert out["plans"] and "без монитора" in " ".join(out["advice"]) and "monitor" not in names(out["plans"][0])


def test_too_small_a_budget_counts_the_monitor(desk):
    alone, both = ask(desk, 30000), ask(desk, 30000, monitor=True)
    assert "ПК с монитором" in both["problem"]
    gap = Decimal(both["closest"]["evaluation"]["total_kgs"]) - Decimal(alone["closest"]["evaluation"]["total_kgs"])
    assert gap == 7799


def test_monitor_changes_nothing_in_the_verdict(desk, db):
    parts = [{"product_id": p["product_id"], "quantity": p["quantity"]} for p in ask(desk, 130000)["plans"][0]["parts"]]
    m = db.query(Product).filter(Product.category == "monitor").first()
    before = desk.post("/api/v1/builds/evaluate", json={"items": parts}).json()
    after = desk.post("/api/v1/builds/evaluate", json={"items": [*parts, {"product_id": str(m.id), "quantity": 2}]}).json()
    assert after["compatibility"] == before["compatibility"]
    assert Decimal(after["total_kgs"]) > Decimal(before["total_kgs"])


def test_the_buyer_names_the_refresh_rate(desk):
    pick = lambda **kw: names(ask(desk, 130000, monitor=True, **kw)["plans"][0])["monitor"]  # noqa: E731
    assert "24B36H" in pick(refresh_rate=100) and "G244F" in pick(refresh_rate=144)
    assert "G244F" in pick(refresh_rate=144, purpose="office")
    out = ask(desk, 130000, monitor=True, refresh_rate=240)
    assert "Full HD от 240 Гц" in " ".join(out["advice"]) and "monitor" not in names(out["plans"][0])
    assert desk.post(URL, json={"budget_kgs": 130000, "monitor": True, "refresh_rate": 99}).status_code == 422
