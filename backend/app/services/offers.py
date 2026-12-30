from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.catalog.sameness import credible_code
from app.core.errors import Conflict, Invalid, NotFound
from app.integrations.base import NormalizedListing, RawListing
from app.integrations.registry import build_adapter
from app.models import MatchCandidate, PriceHistory, Product, ProductOffer, Store
from app.services.matching import MatchDecision, ProductMatchingService
from app.services.products import ProductService

# Shops sell one processor boxed and loose, so these describe an offer. Copied, they would promise a cooler.
PER_OFFER = ("packaging", "boxed_cooler")


class OfferService:
    def __init__(self, db: Session):
        self.db = db
        self.products = ProductService(db)
        self.matching = ProductMatchingService(db)

    def record_state(self, offer: ProductOffer, price, availability: str, now: datetime) -> bool:
        """Set price and stock; write history only when something changed."""
        changed = offer.price_kgs != price or offer.availability_status != availability
        offer.price_kgs, offer.availability_status = price, availability
        offer.last_checked_at = now
        if changed:
            self.db.flush()
            self.db.add(PriceHistory(offer_id=offer.id, price_kgs=price, availability_status=availability,
                                     recorded_at=now))
        return changed

    def apply_decision(self, offer: ProductOffer, item: NormalizedListing, decision: MatchDecision,
                       store: Store) -> str:
        if decision.action == "create":
            decision.product = self.products.create(
                category=item.category, brand=item.brand, model=item.model, mpn=credible_code(item.raw.mpn),
                gtin=item.raw.gtin, image_url=item.raw.image_url, specs=item.specs,
                source="demo" if store.is_demo else "store", is_demo=store.is_demo)
        offer.match_method, offer.match_reason = decision.method, decision.reason
        if decision.product:
            self.link(offer, decision.product, decision.method)
            if decision.action == "match":
                self._fill_gaps(decision.product, item.specs, store)
        else:
            offer.product_id, offer.match_status = None, "needs_review"
            self.db.flush()
            self._drop_candidates(offer)
            for product, score, reason in decision.candidates:
                self.db.add(MatchCandidate(offer_id=offer.id, product_id=product.id, score=score, reason=reason))
        self.db.flush()
        return decision.action

    def link(self, offer: ProductOffer, product: Product, method: str | None) -> None:
        offer.product_id, offer.match_status, offer.match_method = product.id, "matched", method
        self.db.flush()
        self._drop_candidates(offer)
        if not product.image_url and offer.image_url:
            product.image_url = offer.image_url

    def _drop_candidates(self, offer):
        self.db.execute(delete(MatchCandidate).where(MatchCandidate.offer_id == offer.id))

    def _fill_gaps(self, product: Product, specs: dict, store: Store):
        """A second shop may add facts the first one lacked, but never overwrites them."""
        known = {s.key for s in product.specs}
        self.products.set_specs(product, {k: v for k, v in specs.items() if k not in known and k not in PER_OFFER},
                                "demo" if store.is_demo else "store")

    # --- manual review ---

    def _get(self, offer_id) -> ProductOffer:
        offer = self.db.get(ProductOffer, offer_id, with_for_update=True)
        if not offer:
            raise NotFound("Предложение не найдено")
        return offer

    def renormalize(self, offer: ProductOffer, **overrides) -> NormalizedListing:
        raw = RawListing(**{**offer.raw_data, **{k: v for k, v in overrides.items() if v}})
        return build_adapter("manual").normalize_product(raw)

    def resolve_match(self, offer_id, product_id) -> ProductOffer:
        offer = self._get(offer_id)
        product = self.products.get_live(product_id)
        store = self.db.get(Store, offer.store_id)
        if product.is_demo != store.is_demo:
            raise Conflict("Нельзя смешивать демо-данные с настоящими")
        self.link(offer, product, "manual")
        offer.match_reason = "Подтверждено вручную"
        return offer

    def resolve_create(self, offer_id, **overrides) -> ProductOffer:
        offer = self._get(offer_id)
        if offer.match_status == "matched":
            raise Conflict("Предложение уже привязано к товару")
        store = self.db.get(Store, offer.store_id)
        item = self.renormalize(offer, **overrides)
        if not (item.category and item.brand and item.model):
            raise Invalid("Укажите категорию, бренд и модель")
        # Codes are unique per product: creating a second owner would hide a real match.
        decision = self.matching.decide(item, store=store)
        if decision.action == "match":
            raise Conflict(f"Такой товар уже есть: {decision.product.name}. Привяжите предложение к нему")
        self.apply_decision(offer, item, MatchDecision("create", "manual", "Создано вручную"), store)
        return offer

    def reject(self, offer_id) -> ProductOffer:
        offer = self._get(offer_id)
        offer.product_id, offer.match_status, offer.match_method = None, "rejected", "manual"
        self._drop_candidates(offer)
        return offer

    def unlink(self, offer_id) -> ProductOffer:
        """Undo a wrong match: the offer goes back to the queue."""
        offer = self._get(offer_id)
        offer.product_id, offer.match_status, offer.match_method = None, "needs_review", None
        offer.match_reason = "Отвязано вручную"
        return offer
