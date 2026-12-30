import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Select, and_, case, exists, func, or_, select, true
from sqlalchemy.orm import Session, joinedload, selectinload

from app.catalog import identity as idn
from app.catalog.registry import CATEGORIES, SPEC_INDEX, SPECS
from app.core.errors import Invalid
from app.models import PriceHistory, Product, ProductOffer, ProductSpecification, Store
from app.recommendation.standing import MIX, STANDING_KEYS, standing

O, P, S = ProductOffer, Product, ProductSpecification  # noqa: E741


def freshness(offer: ProductOffer, now: datetime | None = None) -> str:
    if not offer.last_checked_at:
        return "unknown"
    age = (now or datetime.now(UTC)) - offer.last_checked_at
    if age <= timedelta(hours=offer.store.fresh_hours):
        return "fresh"
    return "aging" if age <= timedelta(hours=offer.store.stale_hours) else "stale"


def is_valid(offer: ProductOffer) -> bool:
    """May this price be shown as THE price and added to a total? Mirrors valid_offer()."""
    return offer.condition == "new" and is_buyable(offer)


def is_buyable(offer: ProductOffer) -> bool:
    """The same for goods in any condition. Used ones count only when a person asked for them."""
    return (offer.match_status == "matched" and offer.is_active and not offer.is_hidden
            and offer.availability_status == "in_stock" and offer.store.status == "active"
            and freshness(offer) in ("fresh", "aging"))


def valid_offer(used: bool = False):
    """SQL twin of is_valid(), or of is_buyable() with used=True. Needs a join with Store."""
    return and_(
        O.match_status == "matched", O.is_active, O.is_hidden.is_(False), true() if used else O.condition == "new",
        O.availability_status == "in_stock", Store.status == "active",
        O.last_checked_at >= func.now() - func.make_interval(0, 0, 0, 0, Store.stale_hours))


class CatalogRepository:
    def __init__(self, db: Session):
        self.db = db

    # --- products ---

    def _filtered(self, category, brands, q, specs: dict[str, list[str]]) -> Select:
        query = select(P).where(P.merged_into_id.is_(None))
        if category:
            query = query.where(P.category == category)
        if brands:
            query = query.where(P.brand.in_(brands))
        if q:
            for token in idn.tokens(q)[:8]:
                query = query.where(or_(P.normalized_name.contains(token, autoescape=True),
                                        P.mpn_normalized == idn.normalize_mpn(q)))
        for name, values in specs.items():
            query = query.where(self._spec_filter(category, name, values))
        return query

    @staticmethod
    def _spec_filter(category, name, values):
        base, _, suffix = name.rpartition("_")
        index = SPEC_INDEX.get(category or "", {})
        spec, op = (index.get(base), suffix) if suffix in ("min", "max") and base in index else (
            index.get(name), "in")
        if not spec or not spec.filterable:
            raise Invalid(f"Неизвестный фильтр «{name}»")
        try:
            if op != "in":
                bound = Decimal(values[0])
                cond = S.value_num >= bound if op == "min" else S.value_num <= bound
            elif spec.kind == "num":
                cond = S.value_num.in_([Decimal(v) for v in values])
            elif spec.kind == "bool":
                cond = S.value_bool.in_([v == "true" for v in values])
            elif spec.kind == "list":
                cond = or_(*(S.value_list.contains([v]) for v in values))
            else:
                cond = S.value_text.in_(values)
        except ArithmeticError:
            raise Invalid(f"Фильтр «{name}»: ожидается число") from None
        return exists().where(S.product_id == P.id, S.key == spec.key, cond)

    @staticmethod
    def _prices():
        return (select(O.product_id, func.min(O.price_kgs).label("low")).join(Store)
                .where(valid_offer()).group_by(O.product_id).subquery())

    def list_products(self, *, category=None, brands=(), q=None, specs=None, price_min=None, price_max=None,
                      available=False, sort="top", page=1, page_size=24):
        prices = self._prices()
        query = self._filtered(category, brands, q, specs or {}).outerjoin(
            prices, prices.c.product_id == P.id)
        if price_min is not None:
            query = query.where(prices.c.low >= price_min)
        if price_max is not None:
            query = query.where(prices.c.low <= price_max)
        if available:
            query = query.where(prices.c.low.is_not(None))
        total = self.db.scalar(select(func.count()).select_from(query.with_only_columns(P.id).subquery()))
        if sort == "top":
            return self._strongest_first(query, prices.c.low, page, page_size), total
        order = {"price_asc": prices.c.low.asc().nulls_last(), "price_desc": prices.c.low.desc().nulls_last(),
                 "name": P.normalized_name.asc(), "new": P.created_at.desc()}[sort]
        rows = self.db.scalars(query.options(selectinload(P.specs)).order_by(order, P.id)
                               .limit(page_size).offset((page - 1) * page_size))
        return list(rows), total

    def _strongest_first(self, query, low, page: int, page_size: int) -> list[Product]:
        """Buyable before unavailable, then by standing; a mixed list takes the categories in turn."""
        rows = self.db.execute(query.with_only_columns(P.id, P.category, P.brand, P.model, low.label("low"))).all()
        specs = defaultdict(dict)
        found = query.with_only_columns(P.id).subquery()
        for i, key, text, num in self.db.execute(
                select(S.product_id, S.key, S.value_text, S.value_num).join(found, found.c.id == S.product_id)
                .where(S.key.in_(STANDING_KEYS))):
            specs[i][key] = text if text is not None else num
        ranked = []
        for r in rows:
            score = standing(r.category, f"{r.brand} {r.model}", specs[r.id])
            ranked.append(((r.low is None, score is None, -(score or 0),
                            (r.low or 0) if score is not None else -(r.low or 0), str(r.id)), r))
        ranked.sort(key=lambda x: x[0])
        turn, mixed = defaultdict(int), []
        for key, r in ranked:
            mixed.append((key[0], turn[r.category], MIX.index(r.category) if r.category in MIX else 99, r.id))
            turn[r.category] += 1
        ids = [m[3] for m in sorted(mixed, key=lambda m: m[:3])][(page - 1) * page_size:page * page_size]
        products = {p.id: p for p in self.db.scalars(select(P).options(selectinload(P.specs)).where(P.id.in_(ids)))}
        return [products[i] for i in ids]

    def get_product(self, ref: str) -> Product | None:
        """By id or slug; follows a merge to the surviving product."""
        try:
            where = P.id == uuid.UUID(ref)
        except ValueError:
            where = P.slug == ref
        product = self.db.scalar(select(P).where(where))
        if product and product.merged_into_id:
            product = self.db.get(P, product.merged_into_id)
        return product

    def get_many(self, ids) -> dict[uuid.UUID, Product]:
        """Requested id -> live product, following merges."""
        found = {p.id: p for p in self.db.scalars(
            select(P).options(selectinload(P.specs)).where(P.id.in_(ids)))}
        targets = {p.merged_into_id for p in found.values() if p.merged_into_id}
        live = {p.id: p for p in self.db.scalars(
            select(P).options(selectinload(P.specs)).where(P.id.in_(targets)))} if targets else {}
        return {i: live[p.merged_into_id] if p.merged_into_id else p for i, p in found.items()}

    # --- offers ---

    def offers_for(self, product_ids) -> dict[uuid.UUID, list[ProductOffer]]:
        """Every visible offer, best first: buyable by price, then the rest."""
        out = defaultdict(list)
        rows = self.db.scalars(select(O).options(joinedload(O.store)).join(Store).where(
            O.product_id.in_(product_ids), O.match_status == "matched", O.is_hidden.is_(False),
            Store.status.in_(("active", "error"))))
        for o in rows:
            out[o.product_id].append(o)
        for offers in out.values():
            offers.sort(key=lambda o: (not is_valid(o), not o.is_active, o.price_kgs, str(o.id)))
        return out

    def history(self, product_id, days: int) -> list[tuple[ProductOffer, list[PriceHistory]]]:
        since = datetime.now(UTC) - timedelta(days=days)
        offers = [o for o in self.offers_for([product_id]).get(product_id, []) if o.condition == "new"]
        points = defaultdict(list)
        for h in self.db.scalars(select(PriceHistory).where(PriceHistory.offer_id.in_([o.id for o in offers]))
                                 .order_by(PriceHistory.recorded_at)):
            series = points[h.offer_id]
            if h.recorded_at < since:
                series[:] = [h]  # keep the last price before the window as its starting level
            else:
                series.append(h)
        return [(o, points[o.id]) for o in offers]

    # --- facets ---

    def facets(self, category: str) -> dict:
        live = and_(P.category == category, P.merged_into_id.is_(None))
        brands = self.db.execute(select(P.brand, func.count()).where(live).group_by(P.brand)
                                 .order_by(func.count().desc(), P.brand)).all()
        prices = self._prices()
        low, high = self.db.execute(select(func.min(prices.c.low), func.max(prices.c.low)).join(
            P, P.id == prices.c.product_id).where(live)).one()
        element = func.jsonb_array_elements_text(
            case((func.jsonb_typeof(S.value_list) == "array", S.value_list), else_=None)).label("v")
        lists = select(S.key.label("k"), element).join(P).where(live, S.value_list.is_not(None)).subquery()
        counts = defaultdict(list)
        for k, v, n in self.db.execute(select(lists.c.k, lists.c.v, func.count()).group_by(lists.c.k, lists.c.v)):
            counts[k].append((v, n))
        for k, t, num, b, n in self.db.execute(
                select(S.key, S.value_text, S.value_num, S.value_bool, func.count()).join(P)
                .where(live, S.value_list.is_(None)).group_by(S.key, S.value_text, S.value_num, S.value_bool)):
            v = t if t is not None else num if num is not None else b
            counts[k].append((v, n))
        out = []
        for spec in SPECS[category]:
            values = counts.get(spec.key)
            if not spec.filterable or not values:
                continue
            values.sort(key=lambda x: x[0])
            facet = {"key": spec.key, "label": spec.label, "unit": spec.unit, "kind": spec.kind}
            if spec.kind == "num" and len(values) > 8:
                out.append(facet | {"kind": "range", "min": float(values[0][0]), "max": float(values[-1][0])})
            else:
                fmt = {"num": lambda v: f"{float(v):g}", "bool": lambda v: str(v).lower()}.get(spec.kind, str)
                out.append(facet | {"values": [{"value": fmt(v), "count": n} for v, n in values]})
        return {"brands": [{"value": b, "count": n} for b, n in brands], "price_min": low, "price_max": high,
                "specs": out}

    def category_counts(self) -> dict[str, int]:
        rows = dict(self.db.execute(select(P.category, func.count()).where(P.merged_into_id.is_(None))
                                    .group_by(P.category)).all())
        return {c: rows.get(c, 0) for c in CATEGORIES}

    def stores(self) -> list[Store]:
        return list(self.db.scalars(select(Store).order_by(Store.name)))

    def has_demo(self) -> bool:
        return bool(self.db.scalar(select(exists().where(Store.is_demo, Store.status == "active"))))
