"""Enter.kg (Joomla + VirtueMart). The shop allowed reading the site on 2026-12-26; it updates once a day.

A section prints all its goods on one page: full name, price in som, article. So one visit a day to about
25 pages is enough and product pages are never opened. Some sections (processors) hold only subsections,
so those are looked up in the page's own menu. Seen in full: graphics cards, the processors root, the cart.
robots.txt asks for 120 seconds between requests, and PoliteClient keeps to that: a walk takes about an hour.

The page does not state stock. Every listed item has a "Купить" button, and that is what in_stock means here.
"""
import re
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup

from app.catalog.title_facts import guess_category, not_a_part
from app.integrations.base import HealthStatus, IntegrationError, ListingError, RawListing, StoreAdapter
from app.integrations.http import PoliteClient

BASE = "https://enter.kg"
SECTIONS = {
    "/videokarty_bishkek": "gpu", "/processory_bishkek": "cpu", "/materinskie-platy_bishkek": "motherboard",
    "/operativnaya-pamyat_bishkek": "ram", "/vnutrennie-zhestkie-diski_bishkek/ssd": "ssd",
    "/vnutrennie-zhestkie-diski_bishkek/hdd": "hdd", "/bloki-pitaniya-dlya-pk_bishkek": "psu",
    "/korpusa_bishkek": "case", "/sistemy-ohlazhdeniya_bishkek": None,
}


def subsections(html: str, path: str) -> list[str]:
    links = {a["href"].removeprefix(BASE).rstrip("/") for a in BeautifulSoup(html, "html.parser").select("a[href]")}
    return sorted(h for h in links if re.fullmatch(re.escape(path) + r"/[a-z0-9_\-]+", h)
                  and not re.search(r"-detail$|/dir(desc|asc)$|/results", h))


def parse_section(html: str, category: str | None) -> list[RawListing | ListingError]:
    out = []
    for name in BeautifulSoup(html, "html.parser").select(".prouct_name"):  # the site's own spelling
        cell, link = name.find_parent("td"), name.find("a")
        title = re.sub(r"\s+", " ", name.get_text(" ", strip=True))
        price, sku = cell.select_one(".price"), cell.select_one(".sku span")
        product_id = cell.select_one('input[name="virtuemart_product_id[]"]')
        if not (title and price and product_id):
            out.append(ListingError(f"Не разобрана строка «{title[:80]}»"))
            continue
        row = cell.find_parent("tr")
        zoom = row.select_one("img[data-zoom]") if row else None
        plain = row.select_one('img[src*="/images/"]') if row else None  # some goods have only the small picture
        image = (zoom and zoom["data-zoom"]) or (plain and plain["src"]) or None
        out.append(RawListing(
            external_id=product_id["value"], title=title, price=price.get_text(strip=True), category=category,
            sku=sku.get_text(strip=True) if sku else None,
            availability="in_stock" if cell.select_one('[name="addtocart"]') else None,
            url=f"{BASE}{link['href']}" if link and link.get("href", "").startswith("/") else None,
            image_url=urljoin(BASE, image) if image and "noimage" not in image.lower() else None))
    return out


class EnterAdapter(StoreAdapter):
    slug = "enter"

    def __init__(self, config=None, *, client: PoliteClient | None = None):
        super().__init__(config)
        self._client = client or PoliteClient(min_delay=30, timeout=60)

    def fetch_products(self):
        seen, empty = set(), []
        for root, category in SECTIONS.items():
            html = self._client.get(BASE + root).text
            rows = parse_section(html, category)
            for path in subsections(html, root):
                rows += parse_section(self._client.get(BASE + path).text, category)
            if not rows:
                empty.append(root)
                if root == next(iter(SECTIONS)) or len(empty) > len(SECTIONS) // 2:
                    raise IntegrationError(f"Раздел {root} пуст: похоже, сайт изменился")
                yield ListingError(f"Раздел {root} пуст", BASE + root)
            for item in rows:
                if isinstance(item, ListingError):
                    yield item
                    continue
                item.category = item.category or guess_category(item.title)
                junk = not_a_part(item.title) or re.search(r"\bCMP\s?\d+HX", item.title)
                if item.external_id in seen or item.category is None or junk:
                    continue  # repeats, thermal paste and the like, mining cards without video outputs
                seen.add(item.external_id)
                yield item

    def fetch_product_details(self, listing):
        return listing

    def check_availability(self, external_id):
        for item in self.fetch_products():
            if isinstance(item, RawListing) and item.external_id == external_id:
                return item.availability or "unknown"
        return "unknown"

    def health_check(self):
        try:
            rows = parse_section(self._client.get(f"{BASE}/videokarty_bishkek").text, "gpu")
            return HealthStatus(bool(rows), f"Каталог читается, видеокарт: {len(rows)}" if rows else "Список пуст")
        except IntegrationError as e:
            return HealthStatus(False, str(e))

    @classmethod
    def cart_url(cls, items):
        """VirtueMart's own add-to-cart address, which takes several goods at once. Checked live."""
        if not items or not all(i.isdigit() for i, _ in items):
            return None
        pairs = [("option", "com_virtuemart"), ("view", "cart"), ("task", "add")]
        pairs += [("virtuemart_product_id[]", i) for i, _ in items] + [("quantity[]", q) for _, q in items]
        return f"{BASE}/index.php?{urlencode(pairs)}"
