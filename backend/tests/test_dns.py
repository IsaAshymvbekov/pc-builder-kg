"""Markup copied in shape and values from dns-shop.kg on 2026-12-30."""
import json
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.integrations.base import ListingError
from app.integrations.dns.adapter import SHELVES, DnsAdapter, _connectors, listed, parse_product, to_specs
from app.integrations.http import PoliteClient
from app.models import Product, ProductOffer, Store
from app.services.sync import SyncService

ROBOTS = "User-agent: *\nAllow: /\nAllow: /*?page=\nDisallow: /cart/\nDisallow: /order\nDisallow: /*/search/*\nDisallow: /*?sort=\n"
CARD = "13cf59f56b84d582", "/ru/product/13cf59f56b84d582/videokarta-asus-geforce-rtx-5060-dual-oc-edition-advanced-dual-rtx5060-o8g-a/"
GPU = {"Графический процессор": "GeForce RTX 5060", "Код производителя": "[DUAL-RTX5060-O8G-A]", "Объем видеопамяти": "8 ГБ",
       "Тип памяти": "GDDR7", "Длина видеокарты": "228 мм", "Толщина видеокарты": "50 мм", "Рекомендуемый блок питания": "550 Вт",
       "Разъемы дополнительного питания": "8 pin"}


def ld(block):
    return f'<script type="application/ld+json">{json.dumps({"@context": "x", "@graph": [{"@type": "BreadcrumbList"}, block]})}</script>'


def product(name, price, facts, **kw):
    rows = "".join(f'<div class="product-card-characteristics__specs-wrapper"><div class="product-card-characteristics__spec-title">'
                   f'<div> {k} </div></div><div class="product-card-characteristics__spec-values"><div></div><div> {v} </div></div></div>' for k, v in facts.items())
    return ld({"@type": "Product", "name": name, "brand": {"name": kw.get("brand")}, "gtin": kw.get("gtin"), "sku": "5929051",
               "image": ["https://c.dns-shop.ru/a.jpg", "https://c.dns-shop.ru/b.jpg"],
               "offers": {"@type": "Offer", "price": price, "priceCurrency": "KGS", "availability": "https://schema.org/InStock"}}) + rows


def shelf(paths, total):
    return ld({"@type": "Product", "offers": {"@type": "AggregateOffer", "offerCount": total, "offers": [{"@type": "Offer", "url": p} for p in paths]}})


def test_product_page():
    raw = parse_product(product("Видеокарта ASUS GeForce RTX 5060 Dual OC Edition Advanced [DUAL-RTX5060-O8G-A]", 54999, GPU,
                                brand="ASUS", gtin="4711636627450"), *CARD, "gpu")
    n = DnsAdapter(client=object()).normalize_product(raw)
    assert (n.brand, n.model, n.price_kgs, n.availability) == ("ASUS", "GeForce RTX 5060 Dual OC Edition Advanced", Decimal("54999.00"), "in_stock")
    assert raw.mpn == "DUAL-RTX5060-O8G-A" and raw.gtin == "4711636627450" and raw.image_url == "https://c.dns-shop.ru/a.jpg"
    assert n.specs == {"gpu_chip": "RTX 5060", "gpu_vendor": "NVIDIA", "vram_gb": 8, "memory_type": "GDDR7", "length_mm": 228, "thickness_mm": 50,
                       "recommended_psu": 550, "pcie_8pin": 1, "pcie_16pin": 0}
    assert not n.spec_errors
    with pytest.raises(ListingError):
        parse_product("<h1>Пусто</h1>", *CARD, "gpu")


CASES = {
    "cpu": ("Процессор AMD Ryzen 5 3400G OEM", {"Сокет": "AM4", "Общее количество ядер": "4", "Максимальное число потоков": "8", "Базовое тепловыделение": "65 Вт",
            "Тепловыделение (TDP)": "65 Вт", "Тип памяти": "DDR4", "Интегрированное графическое ядро": "есть", "Система охлаждения в комплекте": "нет"},
            {"socket": "AM4", "cores": 4, "tdp": 65, "memory_types": ["DDR4"], "integrated_graphics": True, "boxed_cooler": False}),
    "motherboard": ("Материнская плата ASRock H610M-X D5 Gen5", {"Сокет": "LGA 1700", "Чипсет Intel": "Intel H610", "Форм-фактор": "Micro-ATX", "Тип поддерживаемой памяти": "DDR5",
                    "Количество слотов памяти": "2", "Количество разъемов M.2": "1", "Количество портов SATA": "4", "Максимальный объем памяти": "128 ГБ", "Разъем питания процессора": "1 x 8 pin",
                    "Частота оперативной памяти в разгоне": "6000 МГц, 6400 МГц, 5800 МГц", "Максимальная частота памяти (JEDEC/без разгона)": "5600 МГц"},
                    {"socket": "LGA1700", "chipset": "H610", "form_factor": "Micro-ATX", "memory_type": "DDR5", "memory_slots": 2, "m2_slots": 1, "max_memory_speed": 6400, "eps_8pin": 1}),
    "ram": ("Оперативная память DDR4 UDIMM Apacer NOX [AH4U08G32C28YMBAA-1] 8 ГБ", {"Тип памяти": "DDR4", "Тип модуля памяти": "UDIMM", "Суммарный объем памяти всего комплекта": "8 ГБ",
            "Количество модулей в комплекте": "1 шт", "Тактовая частота": "3200 МГц", "CAS Latency (CL)": "16"},
            {"memory_type": "DDR4", "module_format": "DIMM", "capacity_gb": 8, "modules_count": 1, "speed_mhz": 3200, "latency": 16}),
    "ssd": ("512 ГБ M.2 NVMe накопитель ADATA LEGEND 900 [SLEG-900-512GCS]", {"Тип": "SSD M.2 накопитель", "NVMe": "есть", "Объем накопителя": "512 ГБ", "Физический интерфейс": "PCIe 4.0 x4",
            "Форм-фактор": "2280", "Максимальная скорость последовательного чтения": "6200 Мбайт/сек"}, {"form_factor": "M.2", "interface": "NVMe", "capacity_gb": 512, "read_speed": 6200}),
    "hdd": ("4 ТБ Жесткий диск WD Blue [WD40EZAX]", {"Объем HDD": "4 ТБ", "Интерфейс": "SATA III", "Скорость вращения шпинделя": "5400 об/мин"}, {"capacity_gb": 4000, "interface": "SATA", "rpm": 5400}),
    "psu": ("Блок питания Cougar XTC500 [31XC050.0001P] черный", {"Мощность (номинал)": "500 Вт", "Форм-фактор": "ATX", "Сертификат 80 PLUS": "Standard", "Отстегивающиеся кабели": "нет",
            "Разъемы для питания видеокарты (PCI-E)": "2 x 6+2 pin", "Разъемы для питания процессора (CPU)": "4+4 pin"},
            {"wattage": 500, "form_factor": "ATX", "modularity": "Немодульный", "eps_8pin": 1, "pcie_8pin": 2}),
    "case": ("Корпус GiNZZU B170 черный", {"Форм-фактор совместимых плат": "Standard-ATX, Micro-ATX, Mini-ITX", "Форм-фактор совместимых блоков питания": "ATX",
             "Максимальная длина устанавливаемой видеокарты": "260 мм", "Максимальная высота процессорного кулера": "145 мм", "Вентиляторы в комплекте": "нет",
             "Поддержка фронтальных вентиляторов": "3 x 120 мм, 2 x 140 мм", "Поддержка верхних вентиляторов": "2 x 120 мм", "Поддержка тыловых вентиляторов": "1 x 80 мм", "Поддержка боковых вентиляторов": "нет"},
             {"motherboard_form_factors": ["ATX", "Micro-ATX", "Mini-ITX"], "max_gpu_length_mm": 260, "max_cooler_height_mm": 145, "fans_included": 0, "fan_slots_120": 5}),
    "cooler": ("Система охлаждения DEEPCOOL LE240 V2 PURE WHITE белая", {"Сокет": "AM5, LGA 1150, LGA 1851, LGA 1700, LGA 1151, AM4, LGA 1200, LGA 1151-v2",
               "Монтажный размер радиатора": "120 мм - две секции", "Рассеиваемая мощность, TDP": "280 Вт"}, {"cooler_type": "liquid", "radiator_size": "240", "tdp_rating": 280}),
    "fan": ("Вентилятор DEXP DX92NFDB черный", {"Размер вентилятора": "92 x 92 мм", "Тип разъема питания вентилятора": "3 pin", "Количество вентиляторов в комплекте": "1 шт"}, {"size_mm": 92, "connector": "3 pin", "pack_count": 1}),
    "monitor": ('23.8" Монитор AOC 24B36H черный', {"Диагональ экрана": "23.8 дюйм", "Максимальное разрешение": "1920x1080", "Тип матрицы": "IPS",
                "Частота при максимальном разрешении": "120 Гц"}, {"diagonal": 23.8, "resolution": "1920×1080", "panel": "IPS", "refresh_rate": 120})}


@pytest.mark.parametrize("category", CASES)
def test_every_shelf(category):
    title, facts, want = CASES[category]
    n = DnsAdapter(client=object()).normalize_product(parse_product(product(title, 5999, facts, brand={"psu": "Cougar", "case": "GiNZZU"}.get(category)), "ab" * 8, "/ru/product/x/", category))
    assert n.brand and n.model and not n.spec_errors
    assert {k: n.specs.get(k) for k in want} == want
    if category == "cooler":
        assert {"AM4", "AM5", "LGA1700", "LGA1851"} <= set(n.specs["supported_sockets"])
    if category == "psu":
        assert "pcie_16pin" not in n.specs  # not mentioned is not the same as absent


def test_plugs_that_can_be_misread():
    assert _connectors("2 x 4+4 pin", r"8|4\+4") == "2" and _connectors("8 pin, 4+4 pin", r"8|4\+4") == "2"
    assert _connectors("3 x 6+2 pin, 16 pin (12VHPWR)", r"6\+2|8") == "3" and _connectors("нет", "8") == "0" and _connectors("по запросу", "8") is None
    assert "pcie_8pin" not in to_specs("gpu", {"Разъемы дополнительного питания": "8+8 pin"})
    assert to_specs("gpu", {"Разъемы дополнительного питания": "2 x 8 pin"})["pcie_8pin"] == "2"
    intel = to_specs("cpu", {"Базовое тепловыделение": "65 Вт", "Тепловыделение (TDP)": "117 Вт"})
    assert (intel["tdp"], intel["max_power"]) == ("65", "117")


class Site:
    def __init__(self, broken=False):
        self.hits, self.broken = [], broken

    def __call__(self, r):
        path = str(r.url).removeprefix("https://dns-shop.kg")
        self.hits.append(path)
        if path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if path.startswith("/ru/product/"):
            i = path.split("/")[3]
            return httpx.Response(200, text=product(f"Вентилятор DEXP Model{i[-3:]}", 500, {"Размер вентилятора": "120 x 120 мм"}, brand="DEXP"))
        n, page = list(SHELVES).index(path.split("/ru/category/")[1].split("/?")[0].rstrip("/")), 2 if "page=2" in path else 1
        ids = [f"{n:08x}{k:08x}" for k in (range(20) if page == 1 else range(20, 23))]
        return httpx.Response(200, text="" if self.broken and n == 3 else shelf([f"/ru/product/{i}/slug-{i}/" for i in ids], 23))


def walk(db, site):
    store = Store(slug="dns", name="DNS", status="active", integration_type="dns", integration_config={"trusted_names": True}, fresh_hours=26, stale_hours=72)
    db.add(store)
    db.commit()
    return SyncService(db).run(store, DnsAdapter(client=PoliteClient(transport=httpx.MockTransport(site), sleep=lambda s: None)))


def test_walk_reads_all_pages_and_only_open_addresses(db):
    site = Site()
    run = walk(db, site)
    assert run.products_found == len(SHELVES) * 23 and run.errors_count == 0
    assert not [h for h in site.hits if "sort=" in h or "search" in h or "cart" in h]
    assert db.scalar(select(ProductOffer.product_url).limit(1)).startswith("https://dns-shop.kg/ru/product/")


def test_changed_site_stops_the_walk(db):
    assert walk(db, Site(broken=True)).status == "failed"


def test_blocked_is_not_worked_around(db):
    hits = []

    def closed(r):
        hits.append(str(r.url))
        return httpx.Response(200, text=ROBOTS) if r.url.path == "/robots.txt" else httpx.Response(403)
    assert walk(db, closed).status == "failed" and len(hits) == 2


def test_same_card_in_dns_and_another_shop_is_one_product_with_both_photos(client, db, shop, sync):
    from tests.conftest import gpu
    sync(shop("beta"), [gpu("b", title="ASUS GeForce RTX 5060 Dual OC", brand="ASUS", mpn="DUAL-RTX5060-O8G-A", price="56000", image_url="/img/dead.jpg",
                            url="https://beta.kg/p/1", specs={"gpu_chip": "RTX 5060", "vram_gb": "8"})])
    raw = parse_product(product("Видеокарта ASUS GeForce RTX 5060 Dual OC Edition Advanced [DUAL-RTX5060-O8G-A]", 54999, GPU, brand="ASUS"), *CARD, "gpu")
    sync(shop("dns"), [raw])
    assert len(db.scalars(select(Product)).all()) == 1
    card = client.get("/api/v1/products?category=gpu").json()["items"][0]
    assert card["image_urls"] == ["https://beta.kg/img/dead.jpg", "https://c.dns-shop.ru/a.jpg"]
    assert card["best_offer"]["store_slug"] == "dns" and card["offer_prices"] == ["54999.00", "56000.00"]
    assert listed("<p>")[0] == {}
