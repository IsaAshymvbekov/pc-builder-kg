"""Price lists made by people: Excel or CSV with any headings, title rows and section rows.

Finds the heading row by meaning, treats a text-only row as the section name, and guesses the category
from the section or the product name. Nothing is invented: a row without a readable price is an error.
"""
import hashlib
import io
import re
from collections.abc import Iterable, Iterator
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.catalog.registry import CATEGORIES
from app.catalog.title_facts import guess_category
from app.integrations.base import IntegrationError, ListingError, RawListing

MAX_ROWS = 100_000
# First match wins, so the specific names stand before the general ones.
_COLUMNS = (
    ("mpn", r"part\s?-?n|p/n|\bpn\b|mpn|артикул произв|код произв|партномер"),
    ("gtin", r"штрих|ean|gtin|barcode"),
    ("old_price", r"стар\w* цен|без скидк"),
    ("price", r"розн|цена|price|стоимост"),
    ("title", r"наимен|назван|товар|номенклат|title|product|модель"),
    ("sku", r"артикул|\bкод\b|sku|^id$|code"),
    ("availability", r"налич|остат|кол-?во|количеств|склад|stock|qty"),
    ("brand", r"бренд|производител|brand|vendor"),
    ("category", r"категор|групп|раздел|category"),
    ("url", r"ссылк|url|link"),
    ("image_url", r"фото|картинк|image"),
)


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip()


def _header(row: list[str]) -> dict[str, int] | None:
    found: dict[str, int] = {}
    for i, cell in enumerate(row):
        low = cell.lower()
        if not low or len(low) > 60:
            continue
        kind = next((k for k, pattern in _COLUMNS if re.search(pattern, low)), None)
        if kind == "price" and re.search(r"опт|закуп|дилер", low):
            continue  # wholesale is not what a visitor pays
        if kind and (kind not in found or (kind == "price" and "розн" in low)):
            found[kind] = i
    return found if {"title", "price"} <= found.keys() else None


def _availability(value: str) -> str | None:
    if not value:
        return None
    if m := re.fullmatch(r"[<>~]?\s*(\d+)(?:[.,]\d+)?\+?(?:\s*шт\.?)?", value.lower()):
        return "in_stock" if int(m[1]) else "out_of_stock"
    return "in_stock" if value in ("+", "++", "+++") else "out_of_stock" if value == "-" else value


def parse_rows(rows: Iterable[list], config: dict, currency_hint: str = "") -> Iterator[RawListing | ListingError]:
    mapping = {k.lower(): v for k, v in config.get("category_map", {}).items()}
    labels = {v.lower(): k for k, v in CATEGORIES.items()}
    columns, section, currency, skipped = None, "", "KGS", 0
    for n, raw in enumerate(rows, start=1):
        if n > MAX_ROWS:
            raise IntegrationError(f"В файле больше {MAX_ROWS} строк")
        row = [_text(c) for c in raw]
        if not any(row):
            continue
        if header := _header(row):  # may repeat on each sheet or section
            columns = header
            name = row[header["price"]].lower()
            currency = "USD" if re.search(r"\$|usd|долл|у\.?\s?е", name) else "KGS"
            continue
        if columns is None:
            continue
        cell = lambda k, row=row, c=columns: row[c[k]] if k in c and c[k] < len(row) else ""  # noqa: E731
        title, price = cell("title"), cell("price")
        filled = [c for c in row if c]
        if not price and len(filled) == 1:
            section = filled[0]
            continue
        if not title:
            continue
        category = None
        for source in (cell("category"), section):
            low = source.lower()
            category = category or mapping.get(low) or (low if low in CATEGORIES else None) or labels.get(low) \
                or (guess_category(source) if source else None)
        category = category or guess_category(title)
        if not category:
            skipped += 1
            continue
        if not price:
            yield ListingError(f"Строка {n}: нет цены у «{title}»")
            continue
        key = cell("sku") or cell("mpn") or hashlib.sha256(title.lower().encode()).hexdigest()[:24]
        yield RawListing(
            external_id=key, title=title, price=price, category=category, brand=cell("brand") or None,
            sku=cell("sku") or None, mpn=cell("mpn") or None, gtin=cell("gtin") or None,
            old_price=cell("old_price") or None, currency=currency, availability=_availability(cell("availability")),
            url=cell("url") or None, image_url=cell("image_url") or None)
    if columns is None:
        raise IntegrationError("Не нашли строку заголовков. Нужны колонки с названием и ценой, "
                               "например «Наименование» и «Цена»")


def parse_xlsx(content: bytes, config: dict) -> Iterator[RawListing | ListingError]:
    try:
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, BadZipFile, KeyError, ValueError, OSError) as e:
        raise IntegrationError("Файл Excel не читается. Нужен формат .xlsx: старый .xls пересохраните") from e
    good = 0
    problem: IntegrationError | None = None
    for sheet in book.worksheets:
        try:
            for item in parse_rows((list(r) for r in sheet.iter_rows(values_only=True)), config):
                good += 1
                yield item
        except IntegrationError as e:
            problem = e  # a cover sheet has no prices; only a book without any is a failure
    if not good:
        raise problem or IntegrationError("В файле нет комплектующих для ПК")
