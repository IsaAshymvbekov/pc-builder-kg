"""ORM -> API shapes. Internal fields never leave through here."""
from app.catalog.registry import SPECS
from app.models import Product, ProductOffer
from app.repositories.catalog import CatalogRepository, freshness, is_buyable, is_valid
from app.schemas.public import MissingSpec, OfferOut, ProductCard, ProductDetail, SpecOut


def offer_out(o: ProductOffer) -> OfferOut:
    return OfferOut(
        id=o.id, store_slug=o.store.slug, store_name=o.store.name, price_kgs=o.price_kgs,
        old_price_kgs=o.old_price_kgs, availability=o.availability_status, condition=o.condition,
        freshness=freshness(o), last_checked_at=o.last_checked_at, product_url=o.product_url,
        is_valid=is_valid(o), can_choose=is_buyable(o))


def specs_out(p: Product) -> list[SpecOut]:
    rows = {s.key: s for s in p.specs}
    return [SpecOut(key=d.key, label=d.label, unit=d.unit, value=rows[d.key].value, source=rows[d.key].source)
            for d in SPECS.get(p.category, ()) if d.key in rows]


def _card(p: Product, offers: list[ProductOffer]) -> dict:
    valid = [o for o in offers if is_valid(o)]
    known = [o for o in offers if o.condition == "new"]
    last = max(known, key=lambda o: o.last_checked_at.timestamp() if o.last_checked_at else 0, default=None)
    return dict(
        id=p.id, slug=p.slug, category=p.category, brand=p.brand, model=p.model, name=p.name,
        image_urls=list(dict.fromkeys(filter(None, [p.image_url, *(o.image_url for o in offers)]))),
        is_demo=p.is_demo, specs=specs_out(p),
        best_offer=offer_out(valid[0]) if valid else None, offer_prices=[o.price_kgs for o in valid],
        offers_total=len(offers), last_known=offer_out(last) if last and not valid else None)


def cards(repo: CatalogRepository, products: list[Product]) -> list[ProductCard]:
    offers = repo.offers_for([p.id for p in products])
    return [ProductCard(**_card(p, offers.get(p.id, []))) for p in products]


def detail(repo: CatalogRepository, p: Product) -> ProductDetail:
    offers = repo.offers_for([p.id]).get(p.id, [])
    have = {s.key for s in p.specs}
    return ProductDetail(
        **_card(p, offers), description=p.description, manufacturer_part_number=p.manufacturer_part_number,
        gtin=p.gtin, offers=[offer_out(o) for o in offers],
        missing_specs=[MissingSpec(key=d.key, label=d.label) for d in SPECS.get(p.category, ())
                       if d.critical and d.key not in have])


