from app.integrations.base import HealthStatus, IntegrationPending, StoreAdapter


class PendingAdapter(StoreAdapter):
    """A named source we may not (yet) read. Fails loudly instead of pretending to work."""

    reason = "Интеграция ожидает разрешения магазина"

    def fetch_products(self):
        raise IntegrationPending(self.reason)

    def fetch_product_details(self, listing):
        raise IntegrationPending(self.reason)

    def check_availability(self, external_id):
        raise IntegrationPending(self.reason)

    def health_check(self):
        return HealthStatus(False, self.reason)
