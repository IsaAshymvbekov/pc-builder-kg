
"""Deciding whether two shops are selling the same thing.

Automatic only on hard evidence. Anything softer goes to a human with the reasons attached: a wrong
merge shows people a price for a different product, an unmerged duplicate merely looks untidy.
"""
import re
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.catalog import identity as idn
from app.catalog.sameness import NO_BRAND, credible_code, display_model, essence, same
from app.integrations.base import NormalizedListing
from app.models import Product, ProductOffer, Store

SIMILARITY_FLOOR = 0.35
# If both sides state these and disagree, it is not the same product.
IDENTITY_SPECS = {
    "cpu": ("socket", "cores", "packaging"), "gpu": ("gpu_chip", "vram_gb"),
    "motherboard": ("socket", "chipset", "memory_type", "form_factor"),
    "ram": ("memory_type", "capacity_gb", "modules_count", "speed_mhz"),
    "ssd": ("capacity_gb", "form_factor", "interface"), "hdd": ("capacity_gb",),
    "psu": ("wattage",), "cooler": ("cooler_type", "radiator_size"),
}


@dataclass
class MatchDecision:
    action: str  # match | create | review
    method: str | None = None
    reason: str = ""
    product: Product | None = None
    candidates: list[tuple[Product, Decimal, str]] = field(default_factory=list)


def spec_conflicts(category: str, listing_specs: dict, product: Product) -> list[str]:
    known = {s.key: s.value for s in product.specs}
    return [f"{k}: {listing_specs[k]} ≠ {known[k]}" for k in IDENTITY_SPECS.get(category, ())
            if k in listing_specs and k in known and str(listing_specs[k]).lower() != str(known[k]).lower()]


def essence_of(p: Product):
    return essence(p.category, p.brand, p.model, {s.key: s.value for s in p.specs}, p.manufacturer_part_number)


def _packing(title: str) -> str | None:
    m = re.search(r"\b(box|oem|tray|wof|mpk)\b", title, re.I)
    return {"tray": "oem", "wof": "box"}.get(m[1].lower(), m[1].lower()) if m else None


def line_key_of(category, brand, title: str, raw: dict):
    e = essence(category, brand, title, {}, raw.get("mpn"))
    return (e.words, "white" in e.colours, _packing(title) if category == "cpu" else None) if e else None


def line_key(item: NormalizedListing):
    return line_key_of(item.category, item.brand, item.raw.title, {"mpn": item.raw.mpn})


class ProductMatchingService:
    def __init__(self, db: Session):
        self.db = db

    def _live(self, *where):
        return list(self.db.scalars(select(Product).options(selectinload(Product.specs))
                                    .where(Product.merged_into_id.is_(None), *where).limit(10)))

    def decide(self, item: NormalizedListing, *, store: Store) -> MatchDecision:
        is_demo, trusted = store.is_demo, bool(store.integration_config.get("trusted_names"))
        self.trusted = trusted
        gtin = idn.normalize_gtin(item.raw.gtin)
        mpn = idn.normalize_mpn(credible_code(item.raw.mpn))
        if trusted and item.category and not item.brand:
            # No maker named: a card of its own, never "the same" as somebody else's nameless part.
            item.brand, item.model = NO_BRAND, item.model or display_model(item.category, item.raw.title, item.specs)
        if not item.category or not item.brand or not item.model:
            return MatchDecision("review", reason="Не определены категория, бренд или модель",
                                 candidates=self._similar(item, store))

        same_world = Product.is_demo.is_(is_demo)
        if gtin and (hits := self._live(Product.gtin == gtin, same_world)):
            if self._another_line(item, hits[0], store):
                return self._separate(item)
            return self._guard(item, hits[0], "gtin", "Совпал штрихкод", mpn, gtin)

        if mpn and (hits := self._live(func.lower(Product.brand) == item.brand.lower(),
                                       Product.mpn_normalized == mpn, same_world)):
            if self._another_line(item, hits[0], store):
                return self._separate(item)
            return self._guard(item, hits[0], "mpn", "Совпали бренд и артикул производителя", mpn, gtin)

        if twin := self._twin(item, store):
            return MatchDecision("match", method="brand_model", reason="Тот же товар, записан иначе", product=twin)
        if trusted:
            return MatchDecision("create", method="new_product", reason="Новый товар: такого ещё нет")

        key = idn.model_key(item.model)
        hits = self._live(Product.category == item.category, func.lower(Product.brand) == item.brand.lower(),
                          Product.model_key == key, same_world) if len(key) >= 4 else []
        if len(hits) == 1:
            return self._guard(item, hits[0], "brand_model", "Совпали бренд и точная модель", mpn, gtin)
        if len(hits) > 1:
            return MatchDecision("review", reason="Несколько товаров с такой моделью",
                                 candidates=[(p, Decimal("0.900"), "Та же модель") for p in hits])

        similar = self._similar(item, store)
        if similar:
            return MatchDecision("review", reason="Есть похожие товары, точного совпадения нет",
                                 candidates=similar)
        if gtin or mpn:
            return MatchDecision("create", method="new_product", reason="Новый товар с кодом производителя")
        return MatchDecision("review", reason="Нет штрихкода и артикула производителя: подтвердите новый товар")

    @staticmethod
    def _separate(item: NormalizedListing) -> MatchDecision:
        item.raw.mpn = item.raw.gtin = None  # the codes already belong to its sibling
        return MatchDecision("create", method="new_product", reason="Другая версия: магазин указал чужой код")

    def _another_line(self, item: NormalizedListing, product: Product, store: Store) -> bool:
        """The shop already sells this product, and the new line reads differently: "Eagle" and "Eagle ICE" with one
        code, or one processor boxed and loose. So it is a sibling, whatever the code says."""
        if not self.trusted:
            return False
        mine = line_key(item)
        for title, raw in self.db.execute(select(ProductOffer.raw_title, ProductOffer.raw_data).where(
                ProductOffer.product_id == product.id, ProductOffer.store_id == store.id,
                ProductOffer.condition == item.condition,
                ProductOffer.external_product_id != item.raw.external_id)):
            if mine and line_key_of(item.category, item.brand, title, raw) != mine:
                return True
        return False

    def _twin(self, item: NormalizedListing, store: Store) -> Product | None:
        """The same thing under another name. Never a product this shop already sells as a separate line."""
        mine = essence(item.category, item.brand, item.raw.title, item.specs, item.raw.mpn)
        if not mine:
            return None
        taken = exists().where(ProductOffer.product_id == Product.id, ProductOffer.store_id == store.id,
                               ProductOffer.condition == item.condition,
                               ProductOffer.external_product_id != item.raw.external_id)
        for p in self.db.scalars(select(Product).options(selectinload(Product.specs)).where(
                Product.merged_into_id.is_(None), Product.is_demo.is_(store.is_demo), Product.category == item.category,
                func.lower(Product.brand) == item.brand.lower(), ~taken).order_by(Product.created_at, Product.id)):
            if same(mine, essence_of(p)):
                return p
        return None

    def _guard(self, item, product, method, reason, mpn, gtin) -> MatchDecision:
        """Even a code match is refused when other evidence contradicts it."""
        problems = spec_conflicts(item.category, item.specs, product)
        if product.category != item.category:
            problems.append(f"категория: {item.category} ≠ {product.category}")
        if product.brand.lower() != item.brand.lower():
            problems.append(f"бренд: {item.brand} ≠ {product.brand}")
        if gtin and product.gtin and gtin != product.gtin:
            problems.append("разные штрихкоды")
        if method != "gtin" and mpn and product.mpn_normalized and mpn != product.mpn_normalized:
            problems.append(f"артикул: {item.raw.mpn} ≠ {product.manufacturer_part_number}")
        if problems and self.trusted and method == "mpn":
            # One code for a whole series ("IND-S325S" for 120 GB and 1 TB): the code proves nothing here.
            item.raw.mpn = None
            return MatchDecision("create", method="new_product", reason=f"Другая версия: {'; '.join(problems)}")
        if problems:
            why = f"{reason}, но есть противоречия: {'; '.join(problems)}"
            return MatchDecision("review", reason=why, candidates=[(product, Decimal("0.500"), why)])
        return MatchDecision("match", method=method, reason=reason, product=product)

    def _similar(self, item: NormalizedListing, store: Store):
        name = idn.normalized_name(item.brand or "", item.model or item.raw.title)
        sim = func.similarity(Product.normalized_name, name)
        # A shop does not list one thing twice, so what it already sells under another id is a sibling.
        same_shop = exists().where(ProductOffer.product_id == Product.id, ProductOffer.store_id == store.id,
                                   ProductOffer.condition == item.condition,
                                   ProductOffer.external_product_id != item.raw.external_id)
        where = [Product.merged_into_id.is_(None), Product.is_demo.is_(store.is_demo), sim >= SIMILARITY_FLOOR,
                 ~same_shop]
        if item.category:
            where.append(Product.category == item.category)
        if item.brand:
            where.append(or_(func.lower(Product.brand) == item.brand.lower(), sim >= 0.7))
        rows = self.db.execute(select(Product, sim).options(selectinload(Product.specs)).where(*where)
                               .order_by(sim.desc()).limit(10)).all()
        out = []
        for product, score in rows:
            conflicts = spec_conflicts(item.category or "", item.specs, product)
            diff = idn.variant_conflicts(name, product.normalized_name)
            # Both sides carry a maker's code and the codes differ: a sibling model, not a duplicate.
            mpn = idn.normalize_mpn(item.raw.mpn)
            if mpn and product.mpn_normalized and mpn != product.mpn_normalized:
                continue
            if conflicts:
                continue
            value = Decimal(str(score)) - Decimal("0.1") * min(len(diff), 3)
            reason = "Похожее название" + (f"; отличается: {', '.join(sorted(diff))}" if diff else "")
            out.append((product, max(value, Decimal("0.010")).quantize(Decimal("0.001")), reason))
        return sorted(out, key=lambda c: -c[1])[:5]
