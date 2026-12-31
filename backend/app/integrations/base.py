"""The contract between the outside world and the catalogue.

An adapter yields RawListing. It never touches the database, never matches products and never
decides prices. Everything downstream is identical for every store.
"""
import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin

from app.catalog.identity import canonical_brand, cpu_series, detect_brand, strip_brand
from app.catalog.registry import CATEGORIES, SPEC_INDEX, normalize_value
from app.catalog.sameness import display_model
from app.catalog.title_facts import (
    facts_from_title,
    fix_mixed_script,
    guess_category,
    is_case_fan,
    mpn_from_title,
    short_model,
)
from app.compatibility.platforms import platform_facts


class IntegrationError(Exception):
    error_type = "integration_error"


class AccessNotPermitted(IntegrationError):
    error_type = "access_not_permitted"


class IntegrationPending(IntegrationError):
    error_type = "integration_pending"


class ListingError(IntegrationError):
    """One bad row. The run continues."""

    error_type = "listing_error"

    def __init__(self, message: str, url: str | None = None):
        super().__init__(message)
        self.url = url


@dataclass
class RawListing:
    external_id: str
    title: str
    price: str
    category: str | None = None
    brand: str | None = None
    model: str | None = None
    sku: str | None = None  # the store's own article
    mpn: str | None = None
    gtin: str | None = None
    old_price: str | None = None
    currency: str = "KGS"
    availability: str | None = None
    condition: str = "new"
    url: str | None = None
    image_url: str | None = None
    specs: dict[str, str] = field(default_factory=dict)


@dataclass
class Unchanged:
    """Still in the shop, but not re-read this time. Its price keeps its real age."""

    external_id: str


@dataclass
class NormalizedListing:
    raw: RawListing
    category: str | None
    brand: str | None
    model: str | None
    price_kgs: Decimal
    old_price_kgs: Decimal | None
    availability: str
    condition: str
    specs: dict[str, object]
    spec_errors: list[str]


@dataclass
class HealthStatus:
    ok: bool
    message: str
    checked_at: datetime = field(default_factory=lambda: datetime.now(UTC))


_AVAILABILITY = {
    "in_stock": "in_stock", "true": "in_stock", "в наличии": "in_stock", "есть": "in_stock",
    "есть в наличии": "in_stock", "on_order": "on_order", "под заказ": "on_order", "на заказ": "on_order",
    "out_of_stock": "out_of_stock", "false": "out_of_stock", "нет в наличии": "out_of_stock",
    "нет": "out_of_stock",
}
_CONDITION = {"new": "new", "новый": "new", "новое": "new", "": "new", "used": "used", "б/у": "used",
              "бу": "used", "refurbished": "refurbished", "восстановленный": "refurbished"}


def safe_url(url: str | None) -> str | None:
    """Store data ends up in href and src, so only web addresses pass."""
    url = (url or "").strip()
    return url if url.lower().startswith(("https://", "http://")) else None


def absolute(link: str | None, page: str | None) -> str | None:
    """Shops often write photo addresses without the site: "/images/x.jpg" or "//cdn.shop/x.jpg"."""
    link = (link or "").strip()
    return urljoin(page, link) if link and page and not re.match(r"[a-z][a-z0-9+.\-]*:", link, re.I) else link or None


def parse_money(raw: str | None) -> Decimal | None:
    """'12 500,00 сом' -> 12500.00. Ambiguous input is an error, not a guess."""
    if raw is None or not str(raw).strip():
        return None
    s = str(raw).lower()
    for junk in ("сом", "kgs", "с.", "\u00a0", "\u202f", " "):
        s = s.replace(junk, "")
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", "") if len(tail) == 3 else f"{head.replace(',', '')}.{tail}"
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[1]) == 3):
        s = s.replace(".", "")
    try:
        value = Decimal(s)
    except InvalidOperation:
        raise ListingError(f"Не удалось разобрать цену «{raw}»") from None
    if not value.is_finite() or value < 0 or value >= Decimal("1e12"):
        raise ListingError(f"Недопустимая цена «{raw}»")
    return value.quantize(Decimal("0.01"))


class StoreAdapter(ABC):
    slug: str

    def __init__(self, config: dict | None = None):
        self.config = config or {}

    def prime(self, checked: dict[str, datetime]) -> None:  # noqa: B027
        """Told when each known offer was last read, so an adapter can skip pages that have not changed."""

    @abstractmethod
    def fetch_products(self) -> Iterator[RawListing | ListingError | Unchanged]:
        """Yield every listing of the current snapshot. Raise IntegrationError if the source fails."""

    @abstractmethod
    def fetch_product_details(self, listing: RawListing) -> RawListing: ...

    @abstractmethod
    def check_availability(self, external_id: str) -> str: ...

    @classmethod
    def cart_url(cls, items: list[tuple[str, int]]) -> str | None:
        """Address that opens the shop with these (external_id, quantity) in the cart, if the shop has one."""
        return None

    @abstractmethod
    def health_check(self) -> HealthStatus: ...

    def normalize_product(self, raw: RawListing) -> NormalizedListing:
        if not raw.external_id or not raw.title:
            raise ListingError("Нет идентификатора или названия", raw.url)
        if raw.currency.upper() not in ("KGS", "СОМ"):
            raise ListingError(f"Валюта {raw.currency} не поддерживается: цена должна быть в сомах", raw.url)
        raw.title = fix_mixed_script(raw.title)
        raw.url, raw.image_url = safe_url(raw.url), safe_url(absolute(raw.image_url, raw.url))
        price = parse_money(raw.price)
        if not price:
            raise ListingError(f"Нет цены у «{raw.title}»", raw.url)
        old = parse_money(raw.old_price)
        category = raw.category if raw.category in CATEGORIES else guess_category(raw.title)
        if category in ("case", "psu", "cooler") and is_case_fan(raw.title):
            category = "fan"
        raw.mpn = raw.mpn or mpn_from_title(raw.title)
        brand = canonical_brand(raw.brand) or detect_brand(re.sub(r"(?i)поддержка.*?platforms", " ", raw.title))
        model = (raw.model or "").strip() or None
        if brand:
            model = strip_brand(model or short_model(raw.title), brand)[:200] or None
        specs, errors = {}, []
        for key, value in raw.specs.items():
            spec = SPEC_INDEX.get(category or "", {}).get(key)
            if not spec:
                errors.append(f"Неизвестная характеристика «{key}»")
                continue
            try:
                specs[key] = normalize_value(spec, value)
            except ValueError as e:
                errors.append(str(e))
        for key, value in facts_from_title(category, raw.title).items():
            if key not in specs:
                specs[key] = normalize_value(SPEC_INDEX[category][key], value)
        if category == "cpu" and "series" not in specs and (s := cpu_series(model or raw.title)):
            specs["series"] = s
        for key, value in platform_facts(category, specs).items():
            specs.setdefault(key, value)
        if model:
            model = display_model(category, model, specs)[:200]
        condition = _CONDITION.get((raw.condition or "").strip().lower())
        if condition is None:
            raise ListingError(f"Неизвестное состояние товара «{raw.condition}»", raw.url)
        return NormalizedListing(
            raw=raw, category=category, brand=brand, model=model, price_kgs=price,
            old_price_kgs=old if old and old > price else None,
            availability=_AVAILABILITY.get((raw.availability or "").strip().lower(), "unknown"),
            condition=condition, specs=specs, spec_errors=errors)
