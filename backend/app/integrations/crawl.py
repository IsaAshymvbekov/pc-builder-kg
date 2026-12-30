"""Shared walk for shops read page by page: what to re-read, when to give up, what never to conclude."""
from abc import abstractmethod
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from app.integrations.base import (
    AccessNotPermitted,
    HealthStatus,
    IntegrationError,
    ListingError,
    RawListing,
    StoreAdapter,
    Unchanged,
)
from app.integrations.http import PoliteClient

REREAD_AFTER = timedelta(hours=20)
MAX_FAILURES = 10  # in a row: the site is down, stop asking


class CrawlingAdapter(StoreAdapter):
    delay_seconds, timeout_seconds = 2.0, 30.0
    include_used = False

    def __init__(self, config=None, *, client: PoliteClient | None = None):
        super().__init__(config)
        self._client = client or PoliteClient(
            min_delay=float(self.config.get("delay_seconds", self.delay_seconds)), timeout=self.timeout_seconds)
        self._checked: dict[str, datetime] = {}

    @abstractmethod
    def listing(self) -> Iterator[tuple[str, str]]:
        """(slug, category) of everything on sale. Must raise if a shelf looks suspiciously empty."""

    @abstractmethod
    def read(self, slug: str, category: str) -> RawListing: ...

    def changed_at(self) -> dict[str, datetime]:
        return {}

    def prime(self, checked):
        self._checked = checked

    def _due(self, slug, changed) -> bool:
        last = self._checked.get(slug)
        return last is None or datetime.now(UTC) - last > REREAD_AFTER or changed.get(slug, last) > last

    def fetch_products(self):
        changed, failures = self.changed_at(), 0
        for slug, category in dict(self.listing()).items():
            if not self._due(slug, changed):
                yield Unchanged(slug)
                continue
            try:
                item = self.read(slug, category)
                failures = 0
            except AccessNotPermitted:
                raise
            except IntegrationError as e:
                if not isinstance(e, ListingError):
                    failures += 1
                    if failures >= MAX_FAILURES:
                        raise
                yield Unchanged(slug)  # listed in the shop, so it is not missing
                yield e if isinstance(e, ListingError) else ListingError(str(e))
                continue
            # A used part of unknown make would only clog the review queue.
            if item.condition == "new" or (item.brand and self.config.get("include_used", self.include_used)):
                yield item

    def fetch_product_details(self, listing):
        return self.read(listing.external_id, listing.category)

    def check_availability(self, external_id):
        return self.read(external_id, "fan").availability or "unknown"

    def health_check(self):
        try:
            slug, category = next(iter(self.listing()))
            item = self.read(slug, category)
            return HealthStatus(True, f"Каталог читается. Пример: {item.title}, {item.price} сом")
        except (IntegrationError, StopIteration) as e:
            return HealthStatus(False, str(e) or "Список товаров пуст")
