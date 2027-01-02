"""Real product names from Enter.kg search results and Delta.kg pages, and price lists as people make them."""
import io

import httpx
import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app.catalog.title_facts import facts_from_title, guess_category, mpn_from_title, plugs, short_model
from app.integrations.base import IntegrationError, ListingError
from app.integrations.delta.adapter import DeltaAdapter, listed, parse_product
from app.integrations.feed.adapter import FeedAdapter
from app.integrations.http import PoliteClient
from app.integrations.manual.adapter import ManualAdapter
from app.models import Product, ProductOffer
from app.services.sync import SyncService

ZOTAC = "VGA Card ZOTAC GeForce RTX 5060 AMP CORE 8GB GDDR7 128bit 2xFan 3DP+HDMI (ZT-B50600F2-10M)"
RT400 = ("CPU Cooler PC Cooler RT400 DIGITAL BK (LGA 115X/1200/1700/1851/AM4/AM5), TDP 235W, 4 Heatpipe, "
         "120 mm fan, 2200 RPM")


@pytest.mark.parametrize("title,want", [
    (ZOTAC, "gpu"), ("Кулер для процессора PCCooler R200", "cooler"), ("Кабель питания для видеокарты", None),
    ("Процессор Intel Core i5-12400F Tray Alder Lake", "cpu"), ("Корпус SIGMA SX-1901 (БЕЗ ВЕНТИЛЯТОРОВ)", "case"),
    ("SSD HIKVISION HIKSEMI HS-SSD-WAVE(S) 512GB", "ssd"), ("Ноутбук ASUS Core i5 RTX 4060", None),
    ("Блок питания 400W PC Cooler P1-AF400-N1H 230V", "psu"), ("Материнская плата MSI PRO H610M-E D4", "motherboard"),
    ("Система жидкостного охлаждения PC Cooler DS360 BK", "cooler"), ("Чайник электрический", None)])
def test_category(title, want):
    assert guess_category(title) == want


@pytest.mark.parametrize("title,want", [
    (ZOTAC, "ZT-B50600F2-10M"), ("... 1x HDMI, [GV-N5060WF2OC-8GD]", "GV-N5060WF2OC-8GD"),
    ("ASUS Dual (90YV0PS0-M0NA00)", "90YV0PS0-M0NA00"), ("MSI RTX 5060 (PCI-E 5.0 x16/x8, 8GB)", None),
    ("Кулер (LGA1700/AM5)", None), ("Память (DDR5-6000)", None), ("Corsair 2000D (черный)", None)])
def test_part_number_from_title(title, want):
    assert mpn_from_title(title) == want


@pytest.mark.parametrize("category,title,want", [
    ("gpu", ZOTAC, dict(gpu_chip="RTX 5060", gpu_vendor="NVIDIA", vram_gb="8", memory_type="GDDR7")),
    ("gpu", "Видеокарта MSI GeForce RTX 5060 Ti 16G VENTUS 2X WHITE PLUS",
     dict(gpu_chip="RTX 5060 Ti", gpu_vendor="NVIDIA", vram_gb="16")),
    ("gpu", "Sapphire Pulse RX 7800XT 16GB", dict(gpu_chip="RX 7800 XT", gpu_vendor="AMD", vram_gb="16")),
    ("gpu", "Palit RTX 4070 Ti SUPER", dict(gpu_chip="RTX 4070 Ti SUPER", gpu_vendor="NVIDIA")),
    ("motherboard", "Материнская плата MSI PRO H610M-E D4", dict(chipset="H610", form_factor="Micro-ATX", memory_type="DDR4")),
    ("motherboard", "ASUS PRIME A620AM-K", dict(chipset="A620")),
    ("motherboard", "MSI PRO B650-S WIFI", dict(chipset="B650")),
    ("motherboard", "ASUS PRIME B450M-A II (mATX, AM4, AMD B450, 4x DDR4 4400MHz)",
     dict(chipset="B450", form_factor="mATX", memory_type="DDR4")),
    ("ram", "Оперативная память DDR4 UDIMM 8GB HIKVISION HIKSEMI HSC408U32Z1 3200MHz",
     dict(memory_type="DDR4", speed_mhz="3200", capacity_gb="8GB", module_format="DIMM")),
    ("ram", "Kingston Fury DDR5 2x16GB 6000MHz CL30",
     dict(memory_type="DDR5", speed_mhz="6000", latency="30", modules_count="2", capacity_gb="32", module_format="DIMM")),
    ("cpu", "Процессор Intel Core i5-12400F Tray Alder Lake", dict(packaging="OEM", boxed_cooler="нет", integrated_graphics="нет")),
    ("cpu", "Процессор Intel Core i5-13400 Tray", dict(packaging="OEM", boxed_cooler="нет")),
    ("cooler", RT400, dict(cooler_type="воздушный", tdp_rating="235", supported_sockets="AM4,AM5,LGA1151,LGA1200,LGA1700,LGA1851")),
    ("cooler", "CPU Water Cooler MSI MAG CORELIQUID A13 360, LGA 1700/1851/AM5/AM4, 3*120mm FAN, TDP 250-280W",
     dict(cooler_type="жидкостный", radiator_size="360", tdp_rating="280", supported_sockets="AM4,AM5,LGA1700,LGA1851")),
    ("psu", "Блок питания 400W PC Cooler P1-AF400-N1H 230V", dict(wattage="400")),
    ("psu", "Блок питания DeepCool PK650D 650W 80 PLUS Bronze", dict(wattage="650", efficiency_rating="80 PLUS Bronze"))])
def test_title_facts(category, title, want):
    assert facts_from_title(category, title) == want


def test_short_model_and_plugs():
    assert short_model("MSI RTX 5060 8G VENTUS 2X OC V1 (PCI-E 5.0 x16/x8, 8GB GDDR7)") == "MSI RTX 5060 8G VENTUS 2X OC V1"
    assert short_model("Corsair 2000D (черный)") == "Corsair 2000D (черный)"
    assert plugs("1 × 8-pin") == {"pcie_8pin": "1", "pcie_16pin": "0"}
    assert plugs("2 x 8 pin") == {"pcie_8pin": "2", "pcie_16pin": "0"}
    assert plugs("16 pin (12V-2x6)") == {"pcie_8pin": "0", "pcie_16pin": "1"}
    assert plugs("У большинства не требуется, у части 6 pin") == {} == plugs(None)


def book(*sheets) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for i, rows in enumerate(sheets):
        ws = wb.create_sheet(f"L{i}")
        for r in rows:
            ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


PRICE = [
    ["ООО «Магазин». Прайс-лист на 26.12.2026"], [], ["№", "Артикул", "Наименование", "Цена опт", "Цена розница, сом", "Остаток"],
    ["Видеокарты"], [1, 297328, ZOTAC, 50000, 54335, 3],
    [2, 297329, "VGA Card PALIT GeForce RTX 5060 Dual OC 8GB (NE75060S19P1-GB2063D)", 50000, 54335.0, 0],
    ["Процессоры"], [3, 111, "Процессор Intel Core i5-12400F Tray", 9000, "11 620", ">10"],
    [4, 112, "Процессор Intel Core i7-12700 BOX", None, None, 1],
    ["Бытовая техника"], [5, 900, "Чайник", 1, 900, 5]]


def test_excel_price_list_as_people_make_it(db, shop):
    store = shop("enter-like", integration_config={"trusted_names": True})
    adapter = FeedAdapter({"format": "xlsx"}, content=book([["Контакты"]], PRICE))
    run = SyncService(db).run(store, adapter, source="upload")
    offers = {o.external_product_id: o for o in db.scalars(select(ProductOffer))}
    assert set(offers) == {"297328", "297329", "111"} and run.errors_count == 1  # no price for the i7
    assert offers["297328"].price_kgs == 54335 and offers["297329"].availability_status == "out_of_stock"
    zotac = offers["297328"].product
    assert zotac.manufacturer_part_number == "ZT-B50600F2-10M"
    assert zotac.name == "Zotac GeForce RTX 5060 AMP CORE 8GB"
    cpu = {s.key: s.value for s in offers["111"].product.specs}
    assert cpu["socket"] == "LGA1700" and cpu["boxed_cooler"] is False


def test_part_number_joins_two_shops(db, shop):
    for slug, title in (("a", ZOTAC), ("b", "Видеокарта Zotac RTX 5060 AMP Core [ZT-B50600F2-10M]")):
        rows = [["Название", "Цена"], [title, 54000]]
        SyncService(db).run(shop(slug, integration_config={"trusted_names": True}), FeedAdapter({"format": "xlsx"}, content=book(rows)))
    assert len(db.scalars(select(Product)).all()) == 1 and len(db.scalars(select(ProductOffer)).all()) == 2


def test_dollar_prices_are_refused():
    items = list(FeedAdapter({"format": "xlsx"}, content=book([["Товар", "Цена, $"], ["Процессор Ryzen 5 7600", 200]])).fetch_products())
    with pytest.raises(ListingError, match="USD"):
        ManualAdapter().normalize_product(items[0])


@pytest.mark.parametrize("content", [b"not a zip", book([["a", "b"], [1, 2]]), book([["Название", "Цена"], ["Чайник", 5]])])
def test_unusable_excel(content):
    with pytest.raises(IntegrationError):
        list(FeedAdapter({"format": "xlsx"}, content=content).fetch_products())


def test_free_form_csv():
    text = "Наименование;Цена;Наличие\nПроцессор AMD Ryzen 5 7600 BOX;17 900;есть\n"
    item = next(iter(FeedAdapter(content=text.encode("cp1251")).fetch_products()))
    n = ManualAdapter().normalize_product(item)
    assert (n.category, n.brand, n.price_kgs, n.availability) == ("cpu", "AMD", 17900, "in_stock")


# --- Delta.kg ---

def delta_page(name, price, sku, rows=(), stock="InStock"):
    return (f'<h1 class="ty-product-block-title" itemprop="name">\n {name}</h1><meta itemprop="sku" content="{sku}">'
            f'<meta itemprop="logo" content="https://www.delta.kg/images/x.jpg"><link itemprop="availability" href="http://schema.org/{stock}">'
            f'<meta itemprop="priceCurrency" content="KGS"><meta itemprop="price" content="{price}"><table>'
            + "".join(f"<tr><td>{a} : {b}</td></tr>" for a, b in rows) + "</table>")


GPU = delta_page("Видеокарта MSI GeForce RTX 5060 8G GAMING OC PCI-E 5.0", 54050, 34283, [
    ("Графический процессор", "NVIDIA GeForce RTX 5060"), ("Тип памяти", "GDDR7"), ("Объём памяти", "8 GB"),
    ("Энергопотребление", "155 Вт"), ("Разъём питания", "1 × 8-pin"), ("Рекомендуемый блок питания", "550 Вт"),
    ("Размеры", "248 × 135 × 41 мм")])


def test_delta_product():
    raw = parse_product(GPU, "videokarta-msi", "gpu")
    n = DeltaAdapter(client=object()).normalize_product(raw)
    assert (n.brand, n.model, n.price_kgs, n.availability, raw.sku) == (
        "MSI", "GeForce RTX 5060 8G GAMING OC", 54050, "in_stock", "34283")
    assert n.specs == dict(gpu_chip="RTX 5060", gpu_vendor="NVIDIA", memory_type="GDDR7", vram_gb=8, board_power=155,
                           recommended_psu=550, length_mm=248, thickness_mm=41, pcie_8pin=1, pcie_16pin=0)


def test_delta_listing_ignores_recommendations_and_query_links():
    html = ('<form><a class="product-title" href="https://www.delta.kg/processor-x/">реклама</a></form>'
            '<div class="ty-compact-list__title"><a class="product-title" href="https://www.delta.kg/videokarta-a/">A</a></div>'
            '<div class="ty-compact-list__title"><a class="product-title" href="https://www.delta.kg/b/?x=1">B</a></div>'
            '<a href="https://www.delta.kg/z/page-2/">2</a><a href="https://www.delta.kg/z/page-3/">3</a>')
    assert listed(html) == (["videokarta-a"], 3)


def test_delta_crawl(db, shop):
    hits = []

    def site(r):
        path = r.url.path
        hits.append(str(r.url))
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: Googlebot\nDisallow: /*?*")
        if "/kompyuternye" in path:
            shelf = path.split("kompyuternye-komplektuyuschie/")[-1].strip("/")
            page2 = shelf.endswith("page-2")
            slug = shelf.replace("/", "_").replace(".", "")
            more = '<a href="https://www.delta.kg/p/page-2/">2</a>' if shelf.startswith("videokarty") else ""
            return httpx.Response(200, text=f'<div class="ty-compact-list__title"><a class="product-title" href="https://www.delta.kg/{slug}/">x</a></div>{more}'
                                  if not page2 or more else "")
        return httpx.Response(200, text=GPU if "videokarty" in path else delta_page(f"Деталь MSI {path}", 100, 1))
    store = shop("delta", integration_type="delta", integration_config={"trusted_names": True})
    client = PoliteClient(transport=httpx.MockTransport(site), sleep=lambda s: None)
    run = SyncService(db).run(store, DeltaAdapter(client=client))
    assert run.status == "success" and run.offers_created == 13  # 12 shelves and the second page of cards
    assert "https://www.delta.kg/kompyuternye-komplektuyuschie/kompyutery-i-periferiya/monitory-ru/" in hits
    assert not [h for h in hits if "?" in h or "%" in h]
