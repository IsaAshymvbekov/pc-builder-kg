"""HTTP client that obeys robots.txt. Every networked adapter goes through it."""
import logging
import time
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.integrations.base import AccessNotPermitted, IntegrationError
from app.integrations.robots import Robots

log = logging.getLogger(__name__)
MAX_BYTES = 50 * 1024 * 1024


class PoliteClient:
    def __init__(self, *, min_delay: float = 2.0, retries: int = 3, timeout: float = 30,
                 transport=None, sleep=time.sleep):
        self.user_agent = get_settings().crawler_user_agent
        self._client = httpx.Client(timeout=httpx.Timeout(timeout, connect=15), transport=transport,
                                    follow_redirects=True, headers={"User-Agent": self.user_agent})
        self._min_delay, self._retries, self._sleep = min_delay, retries, sleep
        self._robots: dict[str, Robots] = {}
        self._last: dict[str, float] = {}

    def _rules(self, url: str):
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                r = self._client.get(f"{origin}/robots.txt")
            except httpx.HTTPError as e:
                raise AccessNotPermitted(f"robots.txt недоступен ({e}); без него сайт не читаем") from e
            if r.status_code in (404, 410):
                rp = Robots("")
            elif r.status_code == 200:
                rp = Robots(r.text)
            else:
                raise AccessNotPermitted(f"robots.txt ответил {r.status_code}; без него сайт не читаем")
            self._robots[origin] = rp
        return origin, self._robots[origin]

    def crawl_delay(self, url: str) -> float:
        _, rules = self._rules(url)
        return max(self._min_delay, rules.delay(self.user_agent))

    def get(self, url: str) -> httpx.Response:
        origin, rules = self._rules(url)
        parts = urlsplit(url)
        if not rules.allows(self.user_agent, (parts.path or "/") + (f"?{parts.query}" if parts.query else "")):
            raise AccessNotPermitted(f"robots.txt запрещает {url}")
        delay = self.crawl_delay(url)
        for attempt in range(self._retries + 1):
            wait = self._last.get(origin, -1e9) + delay - time.monotonic()
            if wait > 0:
                self._sleep(wait)
            self._last[origin] = time.monotonic()
            error = None
            try:
                r = self._client.get(url)
                if r.status_code in (401, 403):
                    raise AccessNotPermitted(f"{url} ответил {r.status_code}")
                if r.status_code < 400:
                    if len(r.content) > MAX_BYTES:
                        raise IntegrationError(f"{url}: файл больше 50 МБ")
                    return r
                error = f"HTTP {r.status_code}"
                if r.status_code not in (408, 429) and r.status_code < 500:
                    break
            except httpx.HTTPError as e:
                error = repr(e)
            log.warning("fetch failed url=%s attempt=%s error=%s", url, attempt, error)
            if attempt < self._retries:
                self._sleep(2 ** attempt)
        raise IntegrationError(f"{url}: {error}")
