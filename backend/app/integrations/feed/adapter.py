"""Generic price-list adapter: YML (Yandex Market XML) and CSV, from a URL or a file.

Most CIS shop engines can export YML, so a store that agrees to share a feed is connected by
configuration alone:
  {"url": "...", "format": "yml", "category_map": {"Видеокарты": "gpu"},
   "param_map": {"Длина": "length_mm"}}
"""
import csv
import io
from collections.abc import Iterator

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.catalog.registry import CATEGORIES, SPECS
from app.integrations.base import HealthStatus, IntegrationError, ListingError, RawListing, StoreAdapter
from app.integrations.feed.table import parse_rows, parse_xlsx
from app.integrations.http import PoliteClient

CSV_REQUIRED = {"external_id", "title", "price_kgs"}
CSV_FIELDS = ["external_id", "title", "category", "brand", "model", "mpn", "gtin", "price_kgs", "old_price_kgs",
              "availability", "condition", "url", "image_url", "sku"]


def parse_csv(content: bytes, config: dict | None = None) -> Iterator[RawListing | ListingError]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1251", errors="replace")  # Excel on Windows
    head = text.split("\n", 1)[0]
    delimiter = max(";,\t", key=head.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not CSV_REQUIRED <= set(reader.fieldnames or []):  # not our template: read it like a human price list
        yield from parse_rows(csv.reader(io.StringIO(text), delimiter=delimiter), config or {})
        return
    for n, row in enumerate(reader, start=2):
        def get(k, row=row):
            return (row.get(k) or "").strip() or None
        if not get("external_id") or not get("title"):
            yield ListingError(f"Строка {n}: нет external_id или title")
            continue
        yield RawListing(
            external_id=get("external_id"), title=get("title"), price=get("price_kgs") or "",
            category=get("category"), brand=get("brand"), model=get("model"), sku=get("sku"), mpn=get("mpn"),
            gtin=get("gtin"), old_price=get("old_price_kgs"), availability=get("availability"),
            condition=get("condition") or "new", url=get("url"), image_url=get("image_url"),
            specs={k[5:]: v.strip() for k, v in row.items() if k and k.startswith("spec:") and v and v.strip()})


def _resolve_category(cid: str, cats: dict, mapping: dict) -> str | None:
    """Walk up the store's own tree until something is mapped."""
    seen = set()
    while cid in cats and cid not in seen:
        seen.add(cid)
        name, parent = cats[cid]
        for key in (cid, name):
            if key in mapping:
                return mapping[key]
        for code, label in CATEGORIES.items():
            if name.lower() == label.lower():
                return code
        cid = parent
    return None


def parse_yml(content: bytes, config: dict) -> Iterator[RawListing | ListingError]:
    try:
        root = ElementTree.fromstring(content)
    except (ElementTree.ParseError, DefusedXmlException) as e:
        raise IntegrationError(f"YML не читается: {e}") from e
    cats = {c.get("id", ""): ((c.text or "").strip(), c.get("parentId", "")) for c in root.iter("category")}
    param_map = {k.lower(): v for k, v in config.get("param_map", {}).items()}
    for offer in root.iter("offer"):
        def text(tag, offer=offer):
            return (offer.findtext(tag) or "").strip() or None
        category = _resolve_category(text("categoryId") or "", cats, config.get("category_map", {}))
        if category is None:
            continue  # phones and kettles are not our business
        labels = {s.label.lower(): s.key for s in SPECS[category]} | param_map
        title = text("name") or " ".join(filter(None, (text("typePrefix"), text("vendor"), text("model"))))
        if not offer.get("id") or not title:
            yield ListingError("Предложение без id или названия", text("url"))
            continue
        specs = {}
        for p in offer.iter("param"):
            key = labels.get((p.get("name") or "").strip().lower())
            if key and p.text:
                specs[key] = f"{p.text.strip()} {p.get('unit') or ''}".strip()
        yield RawListing(
            external_id=offer.get("id"), title=title, price=text("price") or "", category=category,
            brand=text("vendor"), model=text("model"), sku=text("shop-sku"), mpn=text("vendorCode"),
            gtin=text("barcode"), old_price=text("oldprice"),
            currency=(text("currencyId") or "не указана"),
            availability=offer.get("available"), url=text("url"), image_url=text("picture"), specs=specs)


class FeedAdapter(StoreAdapter):
    slug = "feed"

    def __init__(self, config=None, *, content: bytes | None = None, client: PoliteClient | None = None):
        super().__init__(config)
        self._content, self._client = content, client

    def _load(self) -> bytes:
        if self._content is None:
            url = self.config.get("url")
            if not url:
                raise IntegrationError("В настройках магазина не указан адрес прайс-листа")
            self._content = (self._client or PoliteClient()).get(url).content
        return self._content

    def fetch_products(self):
        content = self._load()
        fmt = self.config.get("format", "csv")
        if fmt == "yml":
            return parse_yml(content, self.config)
        if fmt == "xlsx":
            return parse_xlsx(content, self.config)
        return parse_csv(content, self.config)

    def fetch_product_details(self, listing):
        return listing  # a feed already carries everything it has

    def check_availability(self, external_id):
        for item in self.fetch_products():
            if isinstance(item, RawListing) and item.external_id == external_id:
                return self.normalize_product(item).availability
        return "unknown"

    def health_check(self):
        try:
            n = sum(isinstance(i, RawListing) for i in self.fetch_products())
            return HealthStatus(n > 0, f"Прайс-лист читается, позиций: {n}")
        except IntegrationError as e:
            return HealthStatus(False, str(e))
