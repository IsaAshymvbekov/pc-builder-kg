"""Delta.kg (CS-Cart). Checked in a browser on 2026-12-26.

robots.txt names only Google, Yandex, Mail.ru and Slurp, and closes every address with "?" or "%" to them.
We keep to the same limits. The site is slow (up to 40 s a page), hence the long timeout and pause.

Traps found on the site: category pages mix in recommended goods from other sections, so only
`.ty-compact-list__title` counts; and the "AMD AM5" shelf also holds AM4 boards, so a shelf never tells
the socket.
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.catalog.title_facts import plugs
from app.integrations.base import IntegrationError, ListingError, RawListing
from app.integrations.crawl import CrawlingAdapter

BASE = "https://www.delta.kg"
ROOT = f"{BASE}/kompyuternye-komplektuyuschie/kompyuternye-komplektuyuschie"
SHELVES = {"processory": "cpu", "materinskie-platy": "motherboard", "operativnaya-pamyat": "ram", "videokarty": "gpu",
           "bloki-pitaniya": "psu", "nakopiteli-dannyh-ru/form-faktor-2.5": "ssd",
           "nakopiteli-dannyh-ru/form-faktor-m.2": "ssd", "korpusa-dlya-pk": "case",
           "sistemy-ohlazhdeniya/kulery-dlya-processorov": "cooler",
           "sistemy-ohlazhdeniya/sistema-zhidkostnogo-ohlazhdeniya": "cooler",
           "sistemy-ohlazhdeniya/ventilyatory-dlya-korpusov": "fan",
           "../kompyutery-i-periferiya/monitory-ru": "monitor"}
MAX_PAGES = 40


def listed(html: str) -> tuple[list[str], int]:
    soup, slugs = BeautifulSoup(html, "html.parser"), []
    for a in soup.select(".ty-compact-list__title a.product-title[href]"):
        path = a["href"].removeprefix(BASE).strip("/")
        if path and not re.search(r"[?%/]|^http", path):
            slugs.append(path)
    pages = [int(m[1]) for a in soup.select('a[href*="/page-"]') if (m := re.search(r"/page-(\d+)/?$", a["href"]))]
    return list(dict.fromkeys(slugs)), max(pages, default=1)


def _table(soup: BeautifulSoup) -> dict[str, str]:
    rows = {}
    for tr in soup.select("table tr"):
        label, sep, value = tr.get_text(" ", strip=True).partition(":")
        if sep and value.strip():
            rows.setdefault(label.strip().lower(), value.strip())
    return rows


def _specs(category: str, t: dict[str, str]) -> dict[str, str]:
    if category != "gpu":
        return {}  # other shelves carry no structured table; the name is parsed downstream
    out = plugs(t.get("разъём питания"))
    dims = sorted(float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", t.get("размеры", "")))
    if len(dims) == 3:
        out |= {"length_mm": str(dims[2]), "thickness_mm": str(dims[0])}
    chip = re.sub(r"^(NVIDIA|AMD)?\s*(GeForce|Radeon)?\s*(™|®)?\s*", "", t.get("графический процессор", ""))
    named = {"gpu_chip": chip, "memory_type": t.get("тип памяти"), "vram_gb": t.get("объём памяти"),
             "board_power": t.get("энергопотребление"), "recommended_psu": t.get("рекомендуемый блок питания")}
    return out | {k: v for k, v in named.items() if v}


def parse_product(html: str, slug: str, category: str) -> RawListing:
    soup, url = BeautifulSoup(html, "html.parser"), f"{BASE}/{slug}/"
    meta = lambda name: (soup.select_one(f'meta[itemprop="{name}"]') or {}).get("content")  # noqa: E731
    name, price, link = soup.select_one("h1"), meta("price"), soup.select_one('link[itemprop="availability"]')
    if not name or not price:
        raise ListingError(f"{slug}: на странице нет названия или цены", url)
    title = re.sub(r"\s+", " ", name.get_text(" ", strip=True))
    image = meta("logo") or meta("image")
    return RawListing(
        external_id=slug, title=title, category=category, price=price, currency=meta("priceCurrency") or "не указана",
        sku=meta("sku"), url=url, image_url=image,
        availability={"InStock": "in_stock", "OutOfStock": "out_of_stock", "PreOrder": "on_order"}.get(
            (link.get("href") if link else "").rsplit("/", 1)[-1]),
        specs=_specs(category, _table(soup)))


class DeltaAdapter(CrawlingAdapter):
    slug = "delta"
    delay_seconds, timeout_seconds = 5.0, 90.0

    def listing(self):
        for shelf, category in SHELVES.items():
            root = urljoin(f"{ROOT}/", f"{shelf}/")
            slugs, pages = listed(self._client.get(root).text)
            if not slugs:
                raise IntegrationError(f"Раздел {shelf} пуст: похоже, сайт изменился")
            yield from ((s, category) for s in slugs)
            for n in range(2, min(pages, MAX_PAGES) + 1):
                yield from ((s, category) for s in listed(self._client.get(f"{root}page-{n}/").text)[0])

    def read(self, slug, category):
        return parse_product(self._client.get(f"{BASE}/{slug}/").text, slug, category)
