"""Pages in fixtures/gshop.json repeat the structure and values seen on gshop.kg on 2026-12-26."""
import json
import pathlib
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from app.integrations.base import ListingError
from app.integrations.gshop.adapter import SHELVES, GshopAdapter, parse_product
from app.integrations.http import PoliteClient
from app.integrations.robots import Robots
from app.models import ParserRun, Product, ProductOffer, Store
from app.services.sync import SyncService

PAGES = json.loads((pathlib.Path(__file__).parent / "fixtures/gshop.json").read_text())
ROBOTS = "User-agent: *\nAllow: /\nDisallow: /cart\nDisallow: /order/\nDisallow: /*?*\nAllow: /og/p/"


def specs(slug):
    page = PAGES[slug]
    raw = parse_product(page["html"], slug, page["category"])
    item = GshopAdapter(client=object()).normalize_product(raw)
    assert not item.spec_errors
    return item, item.specs


@pytest.mark.parametrize("slug,want", [
    ("amd-ryzen-5-7600", dict(socket="AM5", series="Ryzen 7000", cores=6, threads=12, boost_clock=5.1, base_clock=3.8,
                              tdp=65, max_power=88, integrated_graphics=True, memory_types=["DDR5"])),
    ("asus-prime-b760m-a-csm", dict(socket="LGA1700", chipset="B760", form_factor="Micro-ATX", memory_type="DDR5",
                                    memory_slots=4, m2_slots=2, sata_ports=4, max_memory_gb=128, max_memory_speed=7200)),
    ("msi-geforce-rtx-5070-ventus-3x-oc", dict(gpu_chip="RTX 5070", gpu_vendor="NVIDIA", vram_gb=12, memory_type="GDDR7",
                                               length_mm=302, thickness_mm=49, board_power=250, recommended_psu=650,
                                               pcie_16pin=1, pcie_8pin=0)),
    ("corsair-vengeance-ddr5-16", dict(capacity_gb=16, modules_count=1, speed_mhz=6000, latency=30, memory_type="DDR5",
                                       module_format="DIMM")),
    ("kingston-nv3-1tb", dict(capacity_gb=1000, form_factor="M.2", interface="NVMe", read_speed=6000, write_speed=4000)),
    ("msi-mpg-a1000g", dict(wattage=1000, efficiency_rating="80 PLUS Gold", form_factor="ATX", modularity="Модульный")),
    ("deepcool-cc360", dict(motherboard_form_factors=["Micro-ATX", "Mini-ITX"], max_gpu_length_mm=378,
                            max_cooler_height_mm=165, supported_radiators=["120", "240", "360"])),
    ("ardor-n25", dict(cooler_type="air", height_mm=155, tdp_rating=220,
                       supported_sockets=["AM4", "AM5", "LGA1151", "LGA1200", "LGA1700", "LGA1851"])),
    ("deepcool-lq240", dict(cooler_type="liquid", radiator_size="240", tdp_rating=280,
                            supported_sockets=["AM4", "AM5", "LGA1151", "LGA1200", "LGA1700", "LGA1851"])),
])
def test_specs(slug, want):
    assert specs(slug)[1] == want


def test_vague_text_is_not_turned_into_facts():
    item, found = specs("gtx-1650-bu")
    assert item.condition == "used"
    assert not {"pcie_8pin", "pcie_16pin", "memory_type"} & set(found)


def test_page_without_product_data():
    with pytest.raises(ListingError):
        parse_product("<html></html>", "x", "cpu")


class Site:
    def __init__(self, pages):
        self.pages, self.hits, self.modified = pages, [], "2026-12-01T00:00:00.000Z"

    def __call__(self, request):
        path = request.url.path
        self.hits.append(path)
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if path == "/sitemap-products.xml":
            body = "".join(f"<url><loc>https://gshop.kg/product/{s}</loc><lastmod>{self.modified}</lastmod></url>" for s in self.pages)
            return httpx.Response(200, text=f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>')
        if path.startswith("/category/"):
            want = SHELVES[path.removeprefix("/category/")]
            links = [s for s, p in self.pages.items() if p["category"] == want] or ["none"]
            return httpx.Response(200, text='<nav aria-label="Все товары раздела «X»">' + "".join(
                f'<a href="/product/{s}">x</a>' for s in links) + "</nav>")
        page = self.pages.get(path.rsplit("/", 1)[1])
        return httpx.Response(200, text=page["html"]) if page else httpx.Response(404)

    def products(self):
        return [h for h in self.hits if h.startswith("/product/") and h != "/product/none"]


def test_full_run_then_only_what_changed(db):
    store = Store(slug="gshop", name="G", status="active", integration_type="gshop", fresh_hours=24, stale_hours=48,
                  integration_config={"trusted_names": True})
    db.add(store)
    db.commit()
    site = Site(dict(PAGES))

    def run():
        site.hits.clear()
        client = PoliteClient(transport=httpx.MockTransport(site), sleep=lambda s: None)
        return SyncService(db).run(store, GshopAdapter(store.integration_config, client=client))

    first = run()
    new = len(PAGES)  # the used card is stored too, but never as "the price"
    assert (first.offers_created, first.products_created, first.sent_to_review) == (new, new, 0)
    checked = db.scalar(select(func.min(ProductOffer.last_checked_at)))

    run()
    assert site.products() == []  # nothing changed, so known pages were not asked for
    assert db.scalar(select(func.min(ProductOffer.last_checked_at))) == checked  # and prices did not get younger
    assert db.scalar(select(func.max(ProductOffer.missed_checks))) == 0

    site.modified = (datetime.now(UTC) + timedelta(minutes=1)).isoformat()
    run()
    assert len(site.products()) == len(PAGES)

    db.execute(update(ProductOffer).values(last_checked_at=datetime.now(UTC) - timedelta(hours=21)))
    db.commit()
    site.modified = "2026-12-01T00:00:00.000Z"
    run()
    assert len(site.products()) == len(PAGES)
    assert db.scalar(select(func.count()).select_from(Product)) == new


def test_layout_change_fails_loudly(db):
    store = Store(slug="gshop", name="G", status="active", integration_type="gshop", integration_config={},
                  fresh_hours=24, stale_hours=48)
    db.add(store)
    db.commit()

    def handler(r):
        return httpx.Response(200, text="<urlset/>" if r.url.path.endswith(".xml") else "")
    client = PoliteClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    run = SyncService(db).run(store, GshopAdapter(client=client))
    assert run.status == "failed" and "изменился" in run.note
    assert db.scalar(select(func.count()).select_from(ParserRun)) == 1


def test_robots_wildcards_and_groups():
    r = Robots(ROBOTS)
    assert r.allows("PCBuilderKGBot/0.1", "/product/x") and not r.allows("PCBuilderKGBot/0.1", "/catalog?page=2")
    assert not r.allows("PCBuilderKGBot/0.1", "/cart")
    enter = Robots("User-agent: claudebot\nDisallow: /\n\nUser-agent: *\nCrawl-delay: 120\nDisallow: /tmp/\n")
    assert not enter.allows("ClaudeBot/1.0", "/x") and enter.allows("PCBuilderKGBot/0.1", "/x")
    assert enter.delay("PCBuilderKGBot/0.1") == 120
    assert not Robots("User-agent: *\nDisallow: /*.pdf$").allows("b", "/a.pdf")


def test_used_and_new_do_not_flood_review(db, shop, sync):
    """Siblings from one shop are different goods, even when their names are nearly the same."""
    from tests.conftest import gpu
    s = shop(integration_config={"trusted_names": True})
    names = ["Ryzen 5 7600", "Ryzen 5 7600X", "Ryzen 7 7700", "Ryzen 7 7700X"]
    run = sync(s, [gpu(n, title=f"AMD {n}", brand="AMD", mpn=None, category="cpu", specs={}) for n in names])
    assert (run.products_created, run.sent_to_review) == (4, 0)
    other = sync(shop("beta", integration_config={"trusted_names": True}),
                 [gpu("z", title="AMD Ryzen 5 7600 MPK", brand="AMD", mpn=None, category="cpu", specs={})])
    assert (other.products_created, other.sent_to_review) == (0, 0)  # MPK is the same chip in another box
