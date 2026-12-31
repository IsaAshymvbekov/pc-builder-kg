import logging
import zlib
from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.integrations.base import IntegrationError, ListingError, StoreAdapter, Unchanged
from app.models import ParserError, ParserRun, ProductOffer, Store
from app.services.offers import OfferService

log = logging.getLogger(__name__)
MISSES_BEFORE_UNAVAILABLE = 3
# A snapshot this much smaller than what we know looks like a broken source, not a clearance sale.
SUSPICIOUS_SHRINK = 0.5


class SyncService:
    def __init__(self, db: Session):
        self.db = db
        self.offers = OfferService(db)

    def run(self, store: Store, adapter: StoreAdapter, *, source: str = "schedule",
            full_snapshot: bool = True) -> ParserRun:
        # The lock lives on its own connection: the session returns its one to the pool on every commit.
        key = zlib.crc32(store.id.bytes) - 2**31
        with self.db.get_bind().connect() as lock:
            if not lock.scalar(text("SELECT pg_try_advisory_lock(42, :k)"), {"k": key}):
                raise Conflict("Синхронизация этого магазина уже идёт")
            try:
                return self._run(store, adapter, source, full_snapshot)
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(42, :k)"), {"k": key})

    def _run(self, store, adapter, source, full_snapshot) -> ParserRun:
        now = datetime.now(UTC)
        run = ParserRun(store_id=store.id, source=source, started_at=now, status="running", products_found=0,
                        products_created=0, offers_created=0, offers_updated=0, sent_to_review=0,
                        errors_count=0)
        self.db.add(run)
        self.db.flush()
        seen: set[str] = set()
        failed = False
        known = self.db.execute(select(ProductOffer.external_product_id, ProductOffer.last_checked_at).where(
            ProductOffer.store_id == store.id, ProductOffer.is_active, ProductOffer.last_checked_at.is_not(None)))
        adapter.prime(dict(known.all()))
        self.db.commit()  # the run is visible in the admin panel while it goes on
        try:
            for n, listing in enumerate(adapter.fetch_products(), start=1):
                if n % 25 == 0:
                    self.db.commit()  # a crawl may last an hour: keep what is done, hold no long transaction
                if isinstance(listing, Unchanged):
                    run.products_found += 1
                    seen.add(listing.external_id)
                    continue
                if isinstance(listing, ListingError):
                    self._error(run, listing)
                    continue
                run.products_found += 1
                seen.add(listing.external_id)  # present in the shop even if this row is unreadable
                try:
                    with self.db.begin_nested():
                        self._upsert(run, store, adapter.normalize_product(listing), datetime.now(UTC))
                except ListingError as e:
                    self._error(run, e)
                except (SQLAlchemyError, ValueError) as e:
                    log.exception("listing failed store=%s id=%s", store.slug, listing.external_id)
                    self._error(run, ListingError(f"{listing.external_id}: {type(e).__name__}", listing.url))
        except IntegrationError as e:
            failed = True
            run.note = str(e)
            self._error(run, e)

        if not failed and full_snapshot:
            self._handle_missing(run, store, seen, now)
        run.finished_at = datetime.now(UTC)
        if failed or (run.errors_count and run.errors_count >= run.products_found):
            run.status = "failed"
        else:
            run.status = "partial" if run.errors_count else "success"
            store.last_sync_at = run.finished_at
        self.db.commit()
        log.info("sync finished store=%s status=%s found=%s created=%s updated=%s review=%s errors=%s",
                 store.slug, run.status, run.products_found, run.offers_created, run.offers_updated,
                 run.sent_to_review, run.errors_count)
        return run

    def _error(self, run, e: IntegrationError):
        run.errors_count += 1
        self.db.add(ParserError(parser_run_id=run.id, error_type=e.error_type, message=str(e)[:2000],
                                source_url=getattr(e, "url", None)))

    def _upsert(self, run, store, item, now):
        raw = item.raw
        offer = self.db.scalar(select(ProductOffer).where(
            ProductOffer.store_id == store.id, ProductOffer.external_product_id == raw.external_id))
        is_new = offer is None
        if is_new:
            offer = ProductOffer(store_id=store.id, external_product_id=raw.external_id, raw_title=raw.title,
                                 price_kgs=item.price_kgs, availability_status=item.availability,
                                 condition=item.condition, match_status="needs_review", raw_data={})
        identity_changed = not is_new and self._identity(offer.raw_data) != self._identity(asdict(raw))
        offer.raw_title, offer.raw_data = raw.title, asdict(raw)
        offer.external_sku, offer.product_url, offer.image_url = raw.sku, raw.url, raw.image_url
        offer.old_price_kgs, offer.condition = item.old_price_kgs, item.condition
        offer.last_seen_at, offer.missed_checks, offer.is_active = now, 0, True
        if is_new:
            self.db.add(offer)
            self.db.flush()
            offer.price_kgs = None  # force the first history record
            with self.db.no_autoflush:
                self.offers.record_state(offer, item.price_kgs, item.availability, now)
            run.offers_created += 1
        elif self.offers.record_state(offer, item.price_kgs, item.availability, now):
            run.offers_updated += 1

        # A human decision stands until the shop reuses the id for something else.
        decided = offer.match_status in ("matched", "rejected")
        if is_new or identity_changed or not decided:
            action = self.offers.apply_decision(
                offer, item, self.offers.matching.decide(item, store=store), store)
            run.products_created += action == "create"
            run.sent_to_review += action == "review"
        elif offer.product and {k for k in item.specs} - {s.key for s in offer.product.specs}:
            self.offers._fill_gaps(offer.product, item.specs, store)  # the page or our reading of it has improved
        for message in item.spec_errors:
            self._error(run, ListingError(f"{raw.title}: {message}", raw.url))

    @staticmethod
    def _identity(raw: dict) -> tuple:
        """Maker's codes when present; a shop rewording its title must not undo a confirmed match."""
        codes = ("mpn", "gtin") if raw.get("mpn") or raw.get("gtin") else ("title", "brand", "model", "category")
        return tuple((raw.get(k) or "") for k in codes)

    def _handle_missing(self, run, store, seen, now):
        known = list(self.db.scalars(select(ProductOffer).where(
            ProductOffer.store_id == store.id, ProductOffer.is_active,
            or_(ProductOffer.last_seen_at.is_(None), ProductOffer.last_seen_at < now))))
        missing = [o for o in known if o.external_product_id not in seen]
        total = self.db.scalar(select(func.count()).select_from(ProductOffer).where(
            ProductOffer.store_id == store.id, ProductOffer.is_active)) or 0
        if total >= 10 and len(missing) > total * SUSPICIOUS_SHRINK:
            run.note = (f"Пропало {len(missing)} из {total} предложений: похоже на сбой источника, "
                        "наличие не менялось")
            return
        for offer in missing:
            offer.missed_checks += 1
            if offer.missed_checks >= MISSES_BEFORE_UNAVAILABLE:
                self.offers.record_state(offer, offer.price_kgs, "out_of_stock", now)
                offer.is_active = False
