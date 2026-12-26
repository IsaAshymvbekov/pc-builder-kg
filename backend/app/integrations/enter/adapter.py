"""Enter.kg. Pending: see docs/integrations.md.

robots.txt on 2026-12-26: AI crawlers are refused outright, everyone else gets Crawl-delay: 120.
No selectors live here because no page has been inspected; inventing them would be worse than none.
Once the store shares a price list, set integration_type="feed" on the store and this file is not needed.
"""
from app.integrations.pending import PendingAdapter

CATEGORY_URLS = {
    "cpu": "https://enter.kg/processory_bishkek",
    "gpu": "https://enter.kg/videokarty_bishkek",
    "motherboard": "https://enter.kg/materinskie-platy_bishkek",
    "ram": "https://enter.kg/operativnaya-pamyat_bishkek",
    "ssd": "https://enter.kg/vnutrennie-zhestkie-diski_bishkek/ssd",
    "psu": "https://enter.kg/bloki-pitaniya-dlya-pk_bishkek",
    "case": "https://enter.kg/korpusa_bishkek",
    "cooler": "https://enter.kg/sistemy-ohlazhdeniya_bishkek",
}


class EnterAdapter(PendingAdapter):
    slug = "enter"
    reason = ("Enter.kg: нужен прайс-лист или письменное разрешение. robots.txt требует паузу 120 секунд "
              "между запросами, структура страниц не проверена")
