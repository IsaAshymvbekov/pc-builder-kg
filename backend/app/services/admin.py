from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import Conflict, Invalid, NotFound
from app.integrations.registry import ADAPTERS
from app.models import (
    CpuMotherboardSupport,
    MatchCandidate,
    ParserError,
    ParserRun,
    Product,
    ProductOffer,
    Store,
)
from app.repositories.catalog import freshness
from app.schemas.admin import AdminOffer, CandidateOut, CpuSupportOut, Dashboard, ReviewItem, RunOut


class AdminService:
    def __init__(self, db: Session):
        self.db = db

    def store(self, store_id) -> Store:
        store = self.db.get(Store, store_id)
        if not store:
            raise NotFound("Магазин не найден")
        return store

    @staticmethod
    def _age():
        return func.now() - ProductOffer.last_checked_at

    def _bands(self):
        fresh = func.make_interval(0, 0, 0, 0, Store.fresh_hours)
        stale = func.make_interval(0, 0, 0, 0, Store.stale_hours)
        return self._age() <= fresh, and_(self._age() > fresh, self._age() <= stale), self._age() > stale

    def dashboard(self) -> Dashboard:
        n = lambda cond: func.coalesce(func.sum(case((cond, 1), else_=0)), 0)  # noqa: E731
        fresh, aging, stale = self._bands()
        shown = and_(ProductOffer.is_active, ProductOffer.match_status == "matched")
        row = self.db.execute(select(
            func.count(ProductOffer.id), n(and_(shown, fresh)), n(and_(shown, aging)), n(and_(shown, stale)),
            n(ProductOffer.match_status == "needs_review")).join(Store)).one()
        week = datetime.now(UTC) - timedelta(days=7)
        return Dashboard(
            products=self.db.scalar(select(func.count(Product.id)).where(Product.merged_into_id.is_(None))),
            offers=row[0], fresh=row[1], aging=row[2], stale=row[3], needs_review=row[4],
            active_stores=self.db.scalar(select(func.count(Store.id)).where(Store.status == "active")),
            errors_7d=self.db.scalar(select(func.count(ParserError.id)).where(ParserError.created_at >= week)),
            last_sync_at=self.db.scalar(select(func.max(Store.last_sync_at))))

    def patch_store(self, store: Store, changes: dict) -> None:
        if (t := changes.get("integration_type")) and t not in ADAPTERS:
            raise Invalid(f"Нет адаптера «{t}». Есть: {', '.join(ADAPTERS)}")
        for key, value in changes.items():
            setattr(store, key, value)
        if store.stale_hours <= store.fresh_hours:
            raise Invalid("Порог «устарело» должен быть больше порога «свежо»")
        if changes.get("status") == "active":
            store.status_note = None

    def runs(self, store_id=None, limit=50) -> list[RunOut]:
        q = select(ParserRun).options(joinedload(ParserRun.store)).order_by(ParserRun.started_at.desc())
        if store_id:
            q = q.where(ParserRun.store_id == store_id)
        return [RunOut.model_validate({**{k: getattr(r, k) for k in RunOut.model_fields if k != "store_name"},
                                       "store_name": r.store.name}) for r in self.db.scalars(q.limit(limit))]

    def review(self, page: int, page_size: int) -> tuple[list[ReviewItem], int]:
        where = ProductOffer.match_status == "needs_review"
        total = self.db.scalar(select(func.count(ProductOffer.id)).where(where))
        rows = self.db.scalars(
            select(ProductOffer).where(where).options(
                joinedload(ProductOffer.store),
                selectinload(ProductOffer.candidates).joinedload(MatchCandidate.product))
            .order_by(ProductOffer.created_at, ProductOffer.id).limit(page_size).offset((page - 1) * page_size))
        return [ReviewItem(
            offer_id=o.id, store_name=o.store.name, raw_title=o.raw_title, price_kgs=o.price_kgs,
            product_url=o.product_url, reason=o.match_reason,
            **{k: o.raw_data.get(k) for k in ("category", "brand", "model", "mpn", "gtin")},
            candidates=[CandidateOut(product_id=c.product_id, name=c.product.name, slug=c.product.slug,
                                     score=c.score, reason=c.reason)
                        for c in sorted(o.candidates, key=lambda c: -c.score)]) for o in rows], total

    def offers(self, band: str | None, page: int, page_size: int) -> tuple[list[AdminOffer], int]:
        fresh, aging, stale = self._bands()
        q = select(ProductOffer).join(Store).where(ProductOffer.is_active)
        if band == "hidden":
            q = q.where(ProductOffer.is_hidden)
        elif band:
            q = q.where({"fresh": fresh, "aging": aging, "stale": stale}[band])
        total = self.db.scalar(select(func.count()).select_from(q.subquery()))
        rows = self.db.scalars(q.options(joinedload(ProductOffer.store), joinedload(ProductOffer.product))
                               .order_by(ProductOffer.last_checked_at.asc().nulls_first(), ProductOffer.id)
                               .limit(page_size).offset((page - 1) * page_size))
        return [AdminOffer(
            id=o.id, product_name=o.product.name if o.product else None,
            product_slug=o.product.slug if o.product else None, raw_title=o.raw_title, store_name=o.store.name,
            price_kgs=o.price_kgs, availability=o.availability_status, freshness=freshness(o),
            last_checked_at=o.last_checked_at, is_hidden=o.is_hidden, match_status=o.match_status,
            match_method=o.match_method) for o in rows], total

    def cpu_support(self, motherboard_id) -> list[CpuSupportOut]:
        t = CpuMotherboardSupport
        rows = self.db.execute(select(t, Product).join(Product, Product.id == t.cpu_id)
                               .where(t.motherboard_id == motherboard_id).order_by(Product.normalized_name))
        return [CpuSupportOut(cpu_id=cpu.id, cpu_name=cpu.name, supported=r.supported,
                              min_bios_version=r.min_bios_version, source_url=r.source_url) for r, cpu in rows]

    def set_cpu_support(self, motherboard: Product, cpu: Product, supported, min_bios, source_url):
        if motherboard.category != "motherboard" or cpu.category != "cpu":
            raise Conflict("Нужны материнская плата и процессор")
        t = CpuMotherboardSupport
        row = self.db.scalar(select(t).where(t.motherboard_id == motherboard.id, t.cpu_id == cpu.id))
        if not row:
            row = t(motherboard_id=motherboard.id, cpu_id=cpu.id)
            self.db.add(row)
        row.supported, row.min_bios_version, row.source_url = supported, min_bios, source_url
