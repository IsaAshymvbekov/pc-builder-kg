"""G-SHOP (gshop.kg). Checked in a browser on 2026-12-26.

robots.txt lets every crawler read the site except /admin, /auth, /cart, /order/ and any URL with a query
string. Each category page lists all its products in <nav aria-label="Все товары раздела ...">, and each
product page carries schema.org Product data with price, stock and condition. Technical details sit in
`data-feature-key` items and in the tiles under "Характеристики ...".
"""
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from bs4 import BeautifulSoup
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.integrations.base import (
    AccessNotPermitted,
    HealthStatus,
    IntegrationError,
    ListingError,
    RawListing,
    StoreAdapter,
    Unchanged,
)
from app.integrations.http import PoliteClient

BASE = "https://gshop.kg"
CATEGORIES = {"components-cpu": "cpu", "components-motherboard": "motherboard", "components-ram": "ram",
              "components-gpu": "gpu", "components-ssd": "ssd", "components-hdd": "hdd", "components-psu": "psu",
              "components-case": "case", "components-cooler-air": "cooler", "components-cooler-liquid": "cooler",
              "components-fans": "fan"}
REREAD_AFTER = timedelta(hours=20)
MAX_FAILURES = 10  # in a row: the site is down, stop asking


def listed_slugs(html: str) -> list[str]:
    nav = BeautifulSoup(html, "html.parser").select_one('nav[aria-label^="Все товары раздела"]')
    links = nav.select('a[href^="/product/"]') if nav else []
    return list(dict.fromkeys(a["href"].removeprefix("/product/") for a in links))


def sitemap_dates(content: bytes) -> dict[str, datetime]:
    try:
        root = ElementTree.fromstring(content)
    except (ElementTree.ParseError, DefusedXmlException) as e:
        raise IntegrationError(f"Карта сайта не читается: {e}") from e
    ns, out = "{http://www.sitemaps.org/schemas/sitemap/0.9}", {}
    for url in root.iter(f"{ns}url"):
        loc, mod = url.findtext(f"{ns}loc") or "", url.findtext(f"{ns}lastmod")
        if "/product/" in loc and mod:
            out[loc.rsplit("/", 1)[1]] = datetime.fromisoformat(mod.replace("Z", "+00:00"))
    return out


def read_facts(soup: BeautifulSoup) -> dict[str, str]:
    """Label -> text. A tile's second line becomes "<label>/2"."""
    facts = {}
    head = soup.find("h2", string=re.compile("^Характеристики"))
    tiles = head.find_next_sibling() if head else None
    for tile in tiles.find_all(recursive=False) if tiles else ():
        texts = [d.get_text(" ", strip=True).replace("\u00ad", "") for d in tile.find_all("div") if not d.find("div")]
        if len(texts) >= 2:
            facts[texts[1]] = texts[0]
            if len(texts) > 2:
                facts[f"{texts[1]}/2"] = texts[2]
    fits = soup.find("h2", string="Совместимость")
    for tile in fits.find_next_sibling().find_all(recursive=False) if fits else ():  # here the label comes first
        texts = [d.get_text(" ", strip=True) for d in tile.find_all("div") if not d.find("div")]
        if len(texts) >= 2:
            facts[f"Совместимость: {texts[0]}"] = texts[1]
    for item in soup.select("[data-feature-key]"):
        value = item.select_one("[lang]")
        if value:
            facts[item["data-feature-key"]] = value.get_text(" ", strip=True).replace("\u00ad", "")
    return facts


def _num(text: str | None, pattern: str = r"(\d+(?:[.,]\d+)?)") -> str | None:
    m = re.search(pattern, re.sub(r"(?<=\d)\s(?=\d{3}\b)", "", text or ""))
    return m[1] if m else None


def _sockets(text: str) -> str:
    found = re.findall(r"AM\d\+?|\b\d{4}\b|\b115x\b", text)
    return ",".join(["LGA1151" if s == "115x" else s for s in found])


def to_specs(category: str, f: dict[str, str], title: str) -> dict[str, str | None]:
    """Only what the page states. Anything ambiguous is left out and later shows as "no data"."""
    first = lambda *keys: next((f[k] for k in keys if f.get(k)), None)  # noqa: E731
    if category == "cpu":
        graphics = first("Встроенная графика")
        return {"cores": _num(first("Ядра")), "threads": _num(first("Ядра/2")), "boost_clock": _num(first("Частота")),
                "base_clock": _num(first("Частота/2")), "tdp": _num(first("TDP")),
                "max_power": _num(first("Пиковая мощность")), "packaging": first("Комплектация"),
                "integrated_graphics": None if not graphics else "нет" if graphics.lower().startswith("нет") else "да",
                "boxed_cooler": "нет" if (first("Комплектация") or "").upper() == "OEM" else None,
                "socket": first("Совместимость: Сокет", "Сокет"),
                "memory_types": ",".join(re.findall(r"DDR\d", first("Совместимость: Память") or "")) or None}
    if category == "motherboard":
        speed = first("Частота памяти") or ""
        ddr = re.search(r"DDR\d", f"{first('Совместимость: Память', 'Тип памяти') or ''} {title}")
        return {"chipset": first("Чипсет"), "form_factor": first("Форм-фактор"),
                "socket": first("Совместимость: Сокет", "Сокет"),
                "memory_slots": _num(first("Слоты памяти")), "memory_type": ddr[0] if ddr else None,
                "m2_slots": _num(first("Слоты M.2")), "sata_ports": _num(first("Порты SATA")),
                "max_memory_gb": _num(first("Макс. объём памяти")),
                "max_memory_speed": _num(speed, r"разгоном до (\d+)") or _num(speed),
                "bios_flashback": "да" if (first("BIOS Flashback") or "").startswith("Есть") else None}
    if category == "ram":
        kit = re.search(r"(\d+)\s*[×x]\s*\d+", first("Объём/2") or "")
        ddr = re.search(r"DDR\d", title)
        return {"capacity_gb": _num(first("Объём")), "modules_count": kit[1] if kit else None, "module_format": "DIMM",
                "speed_mhz": _num(first("Частота")), "latency": _num(first("Задержка"), r"CL\s?(\d+)"),
                "memory_type": ddr[0] if ddr else None}
    if category == "gpu":
        chip = re.sub(r"^(GeForce|Radeon|Intel)\s+", "", first("Видеочип") or "")
        size = re.search(r"([\d.,]+)\s*[x×]\s*[\d.,]+\s*[x×]\s*([\d.,]+)", first("Размеры (Д x Ш x Т)") or "")
        plug = first("Дополнительное питание") or ""
        # "у большинства моделей..." describes a family, not this card.
        exact = plug and not re.search(r"большинств|част|зависит|или", plug)
        eights = sum(int(n or 1) for n in re.findall(r"(?:(\d)\s*[x×]\s*)?\b[68]\s*pin", plug))
        none = plug.lower().startswith(("не требует", "нет"))
        memory = first("Видеопамять") or ""
        return {"gpu_chip": chip or None, "gpu_vendor": first("Видеочип/2"), "vram_gb": _num(memory),
                "memory_type": memory if len(re.findall(r"DDR\d", memory)) == 1 else None,
                "length_mm": size[1] if size else None, "thickness_mm": size[2] if size else None,
                "board_power": _num(first("Потребление")),
                "recommended_psu": _num(first("Совместимость: Блок питания")),
                "pcie_16pin": ("1" if re.search(r"16\s*pin", plug) else "0") if exact else None,
                "pcie_8pin": "0" if exact and (none or re.fullmatch(r"\D*16\s*pin.*", plug)) else
                str(eights) if exact and eights else None}
    if category in ("ssd", "hdd"):
        bus = f"{first('Интерфейс', 'PCIe', 'Форм-фактор') or ''}" + (" PCIe" if f.get("PCIe") else "")
        shape = first("Форм-фактор") or ("M.2" if f.get("Ключ M.2") or f.get("PCIe") else None)
        out = {"capacity_gb": first("Объём"), "form_factor": shape,
               "interface": bus if re.search(r"NVMe|PCI|SATA", bus) else None}
        if category == "hdd":
            return {**out, "rpm": _num(first("Скорость вращения"))}
        return {**out, "read_speed": _num(first("Скорость")), "write_speed": _num(first("Скорость/2"))}
    if category == "psu":
        cables = " ".join(filter(None, (first("Модульность"), first("Кабели")))).lower()
        form = re.search(r"SFX-L|SFX|TFX|ATX", (first("Стандарт") or "") + " " + (first("Форм-фактор") or ""))
        return {"wattage": _num(first("Мощность")), "efficiency_rating": first("Сертификат"),
                "form_factor": form[0] if form else None,
                "modularity": "Полумодульный" if "част" in cables or "полум" in cables else "Немодульный"
                if "несъ" in cables or "немод" in cables else "Модульный" if cables else None}
    if category == "case":
        gpu, tall = first("Макс. длина видеокарты"), first("Макс. высота кулера")
        rads = sorted(set(re.findall(r"\b(120|140|240|280|360|420)\b", first("Поддержка СЖО", "Радиаторы") or "")))
        return {"motherboard_form_factors": first("Форм-фактор плат"), "max_gpu_length_mm": _num(gpu),
                "max_cooler_height_mm": _num(tall), "supported_radiators": ",".join(rads) or None}
    if category == "cooler":
        sockets = " ".join(filter(None, (first("Сокет"), first("Сокеты AMD"), first("Сокеты Intel"))))
        radiator = first("Размер радиатора", "Радиатор")
        return {"cooler_type": "жидкостный" if radiator else "воздушный", "radiator_size": radiator,
                "supported_sockets": _sockets(sockets) or None,
                "height_mm": None if radiator else _num(first("Высота")),
                "tdp_rating": _num(first("Рассеиваемая мощность", "Рассеивает"))}
    return {"size_mm": _num(first("Размер")), "connector": first("Разъём")}


def parse_product(html: str, slug: str, category: str) -> RawListing:
    soup, url = BeautifulSoup(html, "html.parser"), f"{BASE}/product/{slug}"
    data = None
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            block = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        if isinstance(block, dict) and block.get("@type") == "Product":
            data = block
    offer = (data or {}).get("offers")
    if not isinstance(offer, dict) or not data.get("name"):
        raise ListingError(f"{slug}: на странице нет данных о товаре", url)
    facts, image = read_facts(soup), data.get("image")
    stock = str(offer.get("availability", "")).rsplit("/", 1)[-1]
    state = str(offer.get("itemCondition", "")).rsplit("/", 1)[-1]
    return RawListing(
        external_id=slug, title=data["name"], category=category, brand=(data.get("brand") or {}).get("name"),
        mpn=facts.get("Код производителя"), price=str(offer.get("price") or ""),
        currency=offer.get("priceCurrency") or "не указана", url=url,
        image_url=image[0] if isinstance(image, list) and image else image if isinstance(image, str) else None,
        availability={"InStock": "in_stock", "OutOfStock": "out_of_stock", "PreOrder": "on_order",
                      "BackOrder": "on_order"}.get(stock),
        condition={"UsedCondition": "used", "RefurbishedCondition": "refurbished"}.get(state, "new"),
        specs={k: v for k, v in to_specs(category, facts, data["name"]).items() if v})


class GshopAdapter(StoreAdapter):
    slug = "gshop"

    def __init__(self, config=None, *, client: PoliteClient | None = None):
        super().__init__(config)
        self._client = client or PoliteClient(min_delay=float(self.config.get("delay_seconds", 2)))
        self._checked: dict[str, datetime] = {}

    def prime(self, checked):
        self._checked = checked

    def _listing(self) -> Iterator[tuple[str, str]]:
        seen = set()
        for path, category in CATEGORIES.items():
            slugs = listed_slugs(self._client.get(f"{BASE}/category/components/{path}").text)
            if not slugs:  # a silent empty list would look like the whole shelf was sold out
                raise IntegrationError(f"Раздел {path} пуст: похоже, сайт изменился")
            for slug in slugs:
                if slug not in seen:
                    seen.add(slug)
                    yield slug, category

    def _due(self, slug: str, changed: dict[str, datetime]) -> bool:
        last = self._checked.get(slug)
        return last is None or datetime.now(UTC) - last > REREAD_AFTER or changed.get(slug, last) > last

    def fetch_products(self):
        changed, failures = sitemap_dates(self._client.get(f"{BASE}/sitemap-products.xml").content), 0
        for slug, category in list(self._listing()):
            if not self._due(slug, changed):
                yield Unchanged(slug)
                continue
            try:
                item = parse_product(self._client.get(f"{BASE}/product/{slug}").text, slug, category)
                failures = 0
            except ListingError as e:
                yield Unchanged(slug)
                yield e
                continue
            except AccessNotPermitted:
                raise
            except IntegrationError as e:
                failures += 1
                if failures >= MAX_FAILURES:
                    raise
                yield Unchanged(slug)
                yield ListingError(str(e), f"{BASE}/product/{slug}")
                continue
            # Used parts are one-offs without a model code: they would only clog the review queue.
            if item.condition == "new" or self.config.get("include_used"):
                yield item

    def fetch_product_details(self, listing):
        return parse_product(self._client.get(f"{BASE}/product/{listing.external_id}").text, listing.external_id,
                             listing.category)

    def check_availability(self, external_id):
        page = parse_product(self._client.get(f"{BASE}/product/{external_id}").text, external_id, "fan")
        return page.availability or "unknown"

    def health_check(self):
        try:
            n = len(listed_slugs(self._client.get(f"{BASE}/category/components/components-cpu").text))
            return HealthStatus(n > 0, f"Каталог читается, процессоров: {n}" if n else "Список товаров не найден")
        except IntegrationError as e:
            return HealthStatus(False, str(e))
