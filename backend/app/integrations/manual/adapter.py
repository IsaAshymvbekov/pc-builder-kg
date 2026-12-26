from app.integrations.base import HealthStatus, IntegrationPending
from app.integrations.feed.adapter import FeedAdapter


class ManualAdapter(FeedAdapter):
    """Prices come only from files uploaded in the admin panel."""

    slug = "manual"

    def _load(self):
        if self._content is None:
            raise IntegrationPending("Ручной источник: загрузите CSV или YML в админке")
        return self._content

    def health_check(self):
        return HealthStatus(True, "Ручной импорт: расписания нет")
