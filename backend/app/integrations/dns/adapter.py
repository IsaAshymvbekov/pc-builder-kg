"""DNS (dns-shop.kg). Checked in a browser on 2026-12-30.

robots.txt lets every crawler read the catalogue, `?page=` included; search, cart, orders and filter addresses
are closed and never asked for. A category page lists 20 goods. A product page carries schema.org data (price,
stock, barcode, photos) and a full table of characteristics, the richest of all our shops.
The site stands behind Cloudflare: if it answers 403 the walk stops, and we do not try to get around it.
"""
import json
import re

from bs4 import BeautifulSoup

from app.catalog.title_facts import plugs
from app.integrations.base import IntegrationError, ListingError, RawListing
from app.integrations.crawl import CrawlingAdapter

BASE = "https://dns-shop.kg"
SHELVES = {
    "17a899cd16404e77/processory": "cpu", "17a89a0416404e77/materinskie-platy": "motherboard",
    "17a89a3916404e77/operativnaa-pamat-dimm": "ram", "17a89aab16404e77/videokarty": "gpu",
    "dd58148920724e77/ssd-m2-nakopiteli": "ssd", "8a9ddfba20724e77/ssd-nakopiteli": "ssd",
    "17a8914916404e77/zestkie-diski-35": "hdd", "17a89c2216404e77/bloki-pitania": "psu",
    "17a89c5616404e77/korpusa": "case", "17a9cc2d16404e77/kulery-dla-processorov": "cooler",
    "17a9cc9816404e77/sistemy-zidkostnogo-ohlazdenia": "cooler", "17a9cf0216404e77/ventilatory-dla-korpusa": "fan",
    "17a8943716404e77/monitory": "monitor"}
PAGE_SIZE, MAX_PAGES = 20, 30
_SECTIONS = {"одна": 1, "две": 2, "три": 3, "четыре": 4}


def graph(soup: BeautifulSoup) -> dict:
    """The schema.org Product of a page: one item, or a whole shelf with an AggregateOffer."""
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        for block in data.get("@graph", [data]) if isinstance(data, dict) else ():
            if isinstance(block, dict) and block.get("@type") == "Product":
                return block
    return {}


def listed(html: str) -> tuple[dict[str, str], int]:
    """{id: path} of a shelf page and how many goods the shelf holds."""
    offers = graph(BeautifulSoup(html, "html.parser")).get("offers") or {}
    found = {}
    for o in offers.get("offers") or ():
        if m := re.search(r"/ru/product/([0-9a-f]{12,20})/[^/?#]+/$", o.get("url") or ""):
            found[m[1]] = m[0]
    return found, int(offers.get("offerCount") or 0)


def read_facts(soup: BeautifulSoup) -> dict[str, str]:
    facts = {}
    for row in soup.select(".product-card-characteristics__specs-wrapper"):
        label = row.select_one(".product-card-characteristics__spec-title")
        value = row.select_one(".product-card-characteristics__spec-values")
        if label and value:
            text = lambda e: re.sub(r"\s+", " ", e.get_text(" ", strip=True)).strip()  # noqa: E731
            facts.setdefault(text(label), text(value))
    return facts


def _num(text: str | None) -> str | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text or "")
    return m[0] if m else None


def _yes(text: str | None) -> str | None:
    return None if not text else "нет" if text.lower().startswith("нет") else "да"


def _boards(text: str | None) -> str | None:
    return re.sub(r"standard-?atx", "ATX", text, flags=re.I) if text else None


def _connectors(text: str | None, shape: str) -> str | None:
    """'2 x 6+2 pin' -> 2; '4+4 pin, 8 pin' -> 2. None when the wording is not understood."""
    if not text or text.lower().startswith("нет"):
        return "0" if text else None
    found = [int(n or 1) for n in re.findall(rf"(?:(\d+)\s*[xх×]\s*)?(?<![\d+])(?:{shape})\s*pin", text, re.I)]
    return str(sum(found)) if found else None


def _fans(f: dict[str, str]) -> dict[str, str | None]:
    """'3 x 120 мм, 1 x 140 мм' in the box is 4 fans. Places list alternatives per side: '3 x 120 мм, 2 x 140 мм'."""
    count = lambda text: [(int(n), int(mm)) for n, mm in re.findall(r"(\d+)\s*[xх×]\s*(\d{2,3})", text)]  # noqa: E731
    box, given = f.get("Вентиляторы в комплекте", ""), None
    if box:
        found = count(box)
        given = "0" if box.lower().startswith("нет") else str(sum(n for n, _ in found)) if found else None
    sides = [f[k] for k in f if re.fullmatch(r"Поддержка \w+ вентиляторов", k)]
    places = sum(max((n for n, mm in count(s) if mm == 120), default=0) for s in sides)
    return {"fans_included": given, "fan_slots_120": str(places) if sides else None}


def to_specs(category: str, f: dict[str, str]) -> dict[str, str | None]:
    """Only what the page states; what is missing later shows as "no data"."""
    if category == "cpu":
        base, full = _num(f.get("Базовое тепловыделение")), _num(f.get("Тепловыделение (TDP)"))
        return {"socket": f.get("Сокет"), "cores": _num(f.get("Общее количество ядер")),
                "threads": _num(f.get("Максимальное число потоков")),
                "base_clock": _num(f.get("Базовая частота процессора")),
                "boost_clock": _num(f.get("Максимальная частота в турбо режиме")), "tdp": base or full,
                "max_power": full if base and full and float(full) > float(base) else None,
                "integrated_graphics": _yes(f.get("Интегрированное графическое ядро")),
                "memory_types": ",".join(dict.fromkeys(re.findall(r"DDR\d", f.get("Тип памяти", "")))) or None,
                "boxed_cooler": _yes(f.get("Система охлаждения в комплекте"))}
    if category == "gpu":
        power = f.get("Разъемы дополнительного питания", "")
        chip = re.sub(r"^(NVIDIA|AMD|Intel)?\s*(GeForce|Radeon)?\s*", "", f.get("Графический процессор", ""),
                      flags=re.I)
        return {"gpu_chip": chip or None,
                "vram_gb": _num(f.get("Объем видеопамяти")),
                "memory_type": f.get("Тип памяти"),
                "length_mm": _num(f.get("Длина видеокарты")),
                "thickness_mm": _num(f.get("Толщина видеокарты")),
                "board_power": _num(f.get("Потребляемая мощность")),
                "recommended_psu": _num(f.get("Рекомендуемый блок питания")),
                **({} if re.search(r"\d\s*\+\s*\d", power) else plugs(power))}
    if category == "motherboard":
        speeds = re.findall(r"\d{4,5}", f"{f.get('Частота оперативной памяти в разгоне', '')} "
                                        f"{f.get('Максимальная частота памяти (JEDEC/без разгона)', '')}")
        return {"socket": f.get("Сокет"), "chipset": f.get("Чипсет Intel") or f.get("Чипсет AMD"),
                "form_factor": _boards(f.get("Форм-фактор")), "memory_type": f.get("Тип поддерживаемой памяти"),
                "memory_slots": _num(f.get("Количество слотов памяти")),
                "max_memory_gb": _num(f.get("Максимальный объем памяти")),
                "max_memory_speed": max(speeds, key=int, default=None),
                "m2_slots": _num(f.get("Количество разъемов M.2")),
                "sata_ports": _num(f.get("Количество портов SATA")),
                "eps_8pin": _connectors(f.get("Разъем питания процессора"), r"8|4\+4")}
    if category == "ram":
        kind = f.get("Тип модуля памяти", "")
        return {"memory_type": f.get("Тип памяти"), "module_format": "SO-DIMM" if "SO" in kind.upper() else "DIMM",
                "capacity_gb": f.get("Суммарный объем памяти всего комплекта"),
                "modules_count": _num(f.get("Количество модулей в комплекте")),
                "speed_mhz": _num(f.get("Тактовая частота")),
                "latency": _num(f.get("CAS Latency (CL)"))}
    if category == "ssd":
        m2 = "M.2" in f.get("Тип", "")
        bus = f.get("Физический интерфейс") or f.get("Разъем подключения") or ""
        nvme = "PCI" in bus.upper() or _yes(f.get("NVMe")) == "да"
        return {"capacity_gb": f.get("Объем накопителя"), "form_factor": "M.2" if m2 else "2.5",
                "interface": "NVMe" if nvme else "SATA" if "SATA" in bus.upper() else None,
                "read_speed": _num(f.get("Максимальная скорость последовательного чтения")),
                "write_speed": _num(f.get("Максимальная скорость последовательной записи"))}
    if category == "hdd":
        return {"capacity_gb": f.get("Объем HDD"), "form_factor": "3.5",
                "rpm": _num(f.get("Скорость вращения шпинделя")), "interface": f.get("Интерфейс")}
    if category == "psu":
        cables, grade = f.get("Отстегивающиеся кабели", "").lower(), f.get("Сертификат 80 PLUS", "")
        plug = f.get("Разъемы для питания видеокарты (PCI-E)", "")
        big = re.search(r"16\s*pin|12vhpwr|12v-2x6|12\+4", plug, re.I)
        return {"wattage": _num(f.get("Мощность (номинал)")), "form_factor": _boards(f.get("Форм-фактор")),
                "efficiency_rating": f"80 PLUS {grade}" if grade and not grade.lower().startswith("нет") else None,
                "modularity": "Немодульный" if cables.startswith("нет") else "Полумодульный" if "част" in cables
                else "Модульный" if cables else None,
                "eps_8pin": _connectors(f.get("Разъемы для питания процессора (CPU)"), r"8|4\+4"),
                "pcie_8pin": _connectors(plug, r"6\+2|8"), "pcie_16pin": "1" if big else None}
    if category == "case":
        return {"motherboard_form_factors": _boards(f.get("Форм-фактор совместимых плат")),
                "psu_form_factors": _boards(f.get("Форм-фактор совместимых блоков питания")),
                "max_gpu_length_mm": _num(f.get("Максимальная длина устанавливаемой видеокарты")),
                "max_cooler_height_mm": _num(f.get("Максимальная высота процессорного кулера")), **_fans(f)}
    if category == "cooler":
        found = re.findall(r"AM\d\+?|(?<=LGA )\d{4}|(?<=LGA)\d{4}", f.get("Сокет", ""))
        out = {"supported_sockets": ",".join(dict.fromkeys(found)) or None,
               "tdp_rating": _num(f.get("Рассеиваемая мощность, TDP") or f.get("Рассеиваемая мощность"))}
        if radiator := f.get("Монтажный размер радиатора"):
            m = re.match(r"(\d{3})\s*мм\s*-\s*(\w+)", radiator)
            size = int(m[1]) * _SECTIONS.get(m[2].lower(), 0) if m else 0
            return {**out, "cooler_type": "жидкостный", "radiator_size": str(size) if size else None}
        return {**out, "cooler_type": "воздушный", "height_mm": _num(f.get("Высота"))}
    if category == "monitor":
        return {"diagonal": _num(f.get("Диагональ экрана")), "resolution": f.get("Максимальное разрешение"),
                "refresh_rate": _num(f.get("Частота при максимальном разрешении")), "panel": f.get("Тип матрицы")}
    packed = next((v for k, v in f.items() if re.search(r"вентилятор\w* в (комплекте|упаковке)", k, re.I)), None)
    return {"size_mm": _num(f.get("Размер вентилятора")), "pack_count": _num(packed),
            "connector": f.get("Тип разъема питания вентилятора")}


def parse_product(html: str, product_id: str, path: str, category: str) -> RawListing:
    soup, url = BeautifulSoup(html, "html.parser"), BASE + path
    data = graph(soup)
    offer = data.get("offers") or {}
    if not data.get("name") or not offer.get("price"):
        raise ListingError(f"{path}: на странице нет названия или цены", url)
    facts, image = read_facts(soup), data.get("image")
    code = facts.get("Код производителя", "").strip("[] ")
    return RawListing(
        external_id=product_id, title=re.sub(r"\s+", " ", data["name"]).strip(), category=category,
        brand=(data.get("brand") or {}).get("name"), mpn=code or None, gtin=data.get("gtin"), sku=data.get("sku"),
        price=str(offer["price"]), currency=offer.get("priceCurrency") or "не указана", url=url,
        image_url=image[0] if isinstance(image, list) and image else image if isinstance(image, str) else None,
        availability={"InStock": "in_stock", "LimitedAvailability": "in_stock", "OutOfStock": "out_of_stock",
                      "SoldOut": "out_of_stock", "PreOrder": "on_order", "BackOrder": "on_order"}.get(
            str(offer.get("availability", "")).rsplit("/", 1)[-1]),
        specs={k: v for k, v in to_specs(category, facts).items() if v})


class DnsAdapter(CrawlingAdapter):
    slug = "dns"
    delay_seconds, timeout_seconds = 3.0, 40.0

    def __init__(self, config=None, **kw):
        super().__init__(config, **kw)
        self._paths: dict[str, str] = {}

    def listing(self):
        for shelf, category in SHELVES.items():
            url, seen = f"{BASE}/ru/category/{shelf}/", set()
            for page in range(1, MAX_PAGES + 1):
                found, total = listed(self._client.get(url if page == 1 else f"{url}?page={page}").text)
                fresh = {i: p for i, p in found.items() if i not in seen}
                if page == 1 and not fresh:
                    raise IntegrationError(f"Раздел {shelf} пуст: похоже, сайт изменился")
                self._paths |= fresh
                seen |= fresh.keys()
                yield from ((i, category) for i in fresh)
                if not fresh or len(seen) >= total:
                    break
            if len(seen) < total * 0.8:  # half a shelf would look like the rest was sold out
                raise IntegrationError(f"Раздел {shelf}: прочитано {len(seen)} из {total}")

    def read(self, slug, category):
        path = self._paths.get(slug)
        if not path:
            raise ListingError(f"{slug}: товара нет в списках магазина")
        return parse_product(self._client.get(BASE + path).text, slug, path, category)
