from app.integrations.base import IntegrationError, StoreAdapter
from app.integrations.delta.adapter import DeltaAdapter
from app.integrations.dns.adapter import DnsAdapter
from app.integrations.enter.adapter import EnterAdapter
from app.integrations.feed.adapter import FeedAdapter
from app.integrations.gshop.adapter import GshopAdapter
from app.integrations.itline.adapter import ItlineAdapter
from app.integrations.kivano.adapter import KivanoAdapter
from app.integrations.manual.adapter import ManualAdapter

ADAPTERS: dict[str, type[StoreAdapter]] = {
    a.slug: a for a in (FeedAdapter, ManualAdapter, GshopAdapter, DeltaAdapter, EnterAdapter, DnsAdapter,
                        KivanoAdapter, ItlineAdapter)}
# Types that have nothing to run on a schedule.
UNSCHEDULED = ("manual", "kivano", "itline")


def build_adapter(integration_type: str, config: dict | None = None) -> StoreAdapter:
    try:
        return ADAPTERS[integration_type](config)
    except KeyError:
        raise IntegrationError(f"Нет адаптера «{integration_type}»") from None
