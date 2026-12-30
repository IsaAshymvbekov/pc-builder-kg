"""Deciding whether two shops are selling the same thing.

Automatic only on hard evidence. Anything softer goes to a human with the reasons attached: a wrong
merge shows people a price for a different product, an unmerged duplicate merely looks untidy.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.catalog import identity as idn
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


class ProductMatchingService:
    def __init__(self, db: Session):
        self.db = db

    def _live(self, *where):
        return list(self.db.scalars(select(Product).options(selectinload(Product.specs))
                                    .where(Product.merged_into_id.is_(None), *where).limit(10)))

    def decide(self, item: NormalizedListing, *, store: Store) -> MatchDecision:
        is_demo = store.is_demo
        gtin = idn.normalize_gtin(item.raw.gtin)
        mpn = idn.normalize_mpn(item.raw.mpn)
        if not item.category or not item.brand or not item.model:
            return MatchDecision("review", reason="Не определены категория, бренд или модель",
                                 candidates=self._similar(item, store))

        same_world = Product.is_demo.is_(is_demo)
        if gtin and (hits := self._live(Product.gtin == gtin, same_world)):
            return self._guard(item, hits[0], "gtin", "Совпал штрихкод", mpn, gtin)

        if mpn and (hits := self._live(func.lower(Product.brand) == item.brand.lower(),
                                       Product.mpn_normalized == mpn, same_world)):
            return self._guard(item, hits[0], "mpn", "Совпали бренд и артикул производителя", mpn, gtin)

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
        if store.integration_config.get("trusted_names"):
            return MatchDecision("create", method="new_product", reason="Новый товар: магазин ведёт точные названия")
        return MatchDecision("review", reason="Нет штрихкода и артикула производителя: подтвердите новый товар")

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
        if method == "brand_model" and len(problems) == 1 and problems[0].startswith("артикул:"):
            # Makers give every version its own code: another colour, box or revision. A spare twin in the
            # catalogue is untidy, a price of a different version is wrong.
            return MatchDecision("create", method="new_product", reason=f"Другая версия, {problems[0]}")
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
