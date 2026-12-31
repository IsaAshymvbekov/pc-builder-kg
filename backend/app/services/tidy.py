"""Puts the whole catalogue in order by today's rules: one name, one product, no needless queue.

Runs at every start and after a walk, so a better rule also mends what earlier versions stored. Whatever a person
decided by hand is left alone.
"""
import logging
import re
from collections import defaultdict

from sqlalchemy import exists, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.catalog import identity as idn
from app.catalog.registry import SPEC_INDEX, normalize_value
from app.catalog.sameness import credible_code, display_model, essence, same
from app.catalog.title_facts import not_a_part
from app.core.errors import AppError
from app.models import Product, ProductOffer, Store
from app.services.audit import audit
from app.services.matching import essence_of, line_key_of
from app.services.offers import OfferService
from app.services.products import ProductService

log = logging.getLogger(__name__)
UNLINKED, FAILED = "Отвязано вручную", "Не удалось разобрать"
_REPAIR = ("chipset", "socket")


def _products(db: Session):
    by_hand = exists().where(ProductOffer.product_id == Product.id, ProductOffer.match_method == "manual")
    return list(db.scalars(select(Product).options(selectinload(Product.specs)).where(
        Product.merged_into_id.is_(None), Product.is_demo.is_(False), ~by_hand)
        .order_by(Product.created_at, Product.id)))


def _refresh(p: Product, names: set[str]) -> bool:
    """Brand, name and codes by today's rules."""
    before = (p.brand, p.model, p.manufacturer_part_number)
    for s in p.specs:
        if s.key in _REPAIR and s.value_text and s.source == "store":
            s.value_text = normalize_value(SPEC_INDEX[p.category][s.key], s.value_text)
    brand = idn.canonical_brand(p.brand) or p.brand
    specs = {s.key: s.value for s in p.specs}
    model = display_model(p.category, idn.strip_brand(p.model, brand) if brand != p.brand else p.model, specs)[:200]
    p.brand, p.model = brand, min(names, key=_junk) if names else model or p.model
    if p.manufacturer_part_number and not credible_code(p.manufacturer_part_number):
        p.manufacturer_part_number = p.mpn_normalized = None
    p.normalized_name, p.model_key = idn.normalized_name(p.brand, p.model), idn.model_key(p.model)
    return before != (p.brand, p.model, p.manufacturer_part_number)


def _junk(model: str) -> tuple:
    """Smaller is a better name: no characteristics, no shouting, short."""
    shouting = len(re.findall(r"\b[A-Z]{4,}\b", model))
    return (len(re.findall(r"[(\[/*]|\d\s?(?:pin|mhz|ghz|bit|v)\b|\b(?:oem|box)\b", model, re.I)), len(model) > 60,
            shouting, len(model), model)


def _review_lines(db: Session, offers: OfferService) -> tuple[int, dict]:
    """Take out lines that earlier versions put on a wrong card, and collect the names shops use for each card."""
    split, names = 0, defaultdict(set)
    cards = {p.id: p for p in _products(db)}
    lines: dict = defaultdict(list)
    for o in db.scalars(select(ProductOffer).where(ProductOffer.match_status == "matched",
                                                   ProductOffer.product_id.in_(cards))
                        .order_by(ProductOffer.created_at, ProductOffer.id)):
        lines[o.product_id].append(o)
    for product_id, group in lines.items():
        p, seen = cards[product_id], {}
        card = essence_of(p)
        items, card_keys = [], {s.key for s in p.specs}
        for o in group:
            try:
                item = offers.renormalize(o)
            except Exception:  # noqa: BLE001  an unreadable line stays where it is
                log.exception("line not re-read: %s", o.id)
                continue
            if any(k not in card_keys for k in item.specs):  # facts we have learned to read since
                offers._fill_gaps(p, item.specs, db.get(Store, o.store_id))
                card_keys = {s.key for s in p.specs}
            items.append((o, item, essence(p.category, p.brand, o.raw_title, item.specs, item.raw.mpn)))
        # The line that reads like the card itself goes first, so it is the sibling that leaves.
        items.sort(key=lambda x: not (card and x[2] and x[2].words == card.words))
        for o, item, e in items:
            key, seller = line_key_of(p.category, p.brand, o.raw_title, o.raw_data), (o.store_id, o.condition)
            by_code = o.match_method in ("mpn", "gtin")
            wrong = len(group) > 1 and e and card and (
                (seller in seen and seen[seller] != key)
                or (not by_code and o is not items[0][0] and e.words != items[0][2].words))
            if wrong:
                o.product_id, o.match_status, o.match_method = None, "needs_review", None
                o.match_reason = "Строка другого товара, разбираем заново"
                split += 1
                continue
            seen.setdefault(seller, key)
            if item.model:
                names[product_id].add(item.model)
    db.commit()
    return split, names


def _merge(db: Session, products: ProductService, source: Product, target: Product) -> bool:
    try:
        with db.begin_nested():
            names = source.name, target.name
            products.merge(source.id, target.id)
            audit(db, None, "product.auto_merge", "product", target.id, source=str(source.id), source_name=names[0],
                  target_name=names[1])
        return True
    except (SQLAlchemyError, AppError) as e:
        log.warning("merge skipped: %s -> %s: %s", source.id, target.id, e)
        return False


def tidy(db: Session) -> dict[str, int]:
    products, offers = ProductService(db), OfferService(db)
    done = {"renamed": 0, "split": 0, "merged": 0, "resolved": 0, "left": 0}
    done["split"], names = _review_lines(db, offers)
    for p in _products(db):
        try:
            with db.begin_nested():
                done["renamed"] += _refresh(p, names[p.id])
                db.flush()
        except SQLAlchemyError:  # the tidy brand and code already belong to a twin: join them
            db.refresh(p)
            twin = db.scalar(select(Product).where(
                Product.merged_into_id.is_(None), Product.is_demo.is_(False), Product.id != p.id,
                Product.mpn_normalized == p.mpn_normalized, Product.category == p.category,
                Product.brand == (idn.canonical_brand(p.brand) or p.brand))) if p.mpn_normalized else None
            if twin:
                done["merged"] += _merge(db, products, p, twin)
    db.commit()

    sellers: dict = defaultdict(set)
    for product_id, store_id, condition in db.execute(select(
            ProductOffer.product_id, ProductOffer.store_id, ProductOffer.condition)
            .where(ProductOffer.product_id.is_not(None))):
        sellers[product_id].add((store_id, condition))
    shelves: dict = defaultdict(list)
    for p in _products(db):
        if e := essence_of(p):
            shelves[(e.category, e.brand, e.words)].append((p, e))
    for group in shelves.values():
        group.sort(key=lambda x: -len(x[0].specs))  # the fullest card stays
        kept: list = []
        for p, e in group:
            # One shop does not list a thing twice: two of its lines are two things.
            home = next((k for k, ke in kept if same(e, ke) and not sellers[p.id] & sellers[k.id]), None)
            if home and _merge(db, products, p, home):
                sellers[home.id] |= sellers[p.id]
                done["merged"] += 1
            else:
                kept.append((p, e))
    db.commit()

    queue = list(db.scalars(select(ProductOffer).join(Store).where(
        ProductOffer.match_status == "needs_review", Store.is_demo.is_(False))
        .order_by(ProductOffer.created_at, ProductOffer.id)))
    for n, offer in enumerate(queue, 1):
        if n % 50 == 0:
            db.commit()  # one bad line must not undo the work on the rest
        if (offer.match_reason or "").startswith(UNLINKED):
            done["left"] += 1
            continue
        offer_id, store = offer.id, db.get(Store, offer.store_id)
        try:
            with db.begin_nested():
                if not_a_part(offer.raw_title):
                    offers.reject(offer.id)
                    done["resolved"] += 1
                    continue
                item = offers.renormalize(offer)
                action = offers.apply_decision(offer, item, offers.matching.decide(item, store=store), store)
            done["left" if action == "review" else "resolved"] += 1
        except Exception as e:  # noqa: BLE001  whatever it is, the next offer must get its turn
            log.exception("offer left in the queue: %s", offer_id)
            done["left"] += 1
            why = f"{FAILED}: {type(e).__name__}: {str(e).partition(chr(10))[0][:300]}"
            db.execute(update(ProductOffer).where(ProductOffer.id == offer_id).values(match_reason=why))
    db.commit()
    log.info("tidy: %s", done)
    return done
