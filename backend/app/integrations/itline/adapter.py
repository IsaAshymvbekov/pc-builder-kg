from app.integrations.pending import PendingAdapter


class ItlineAdapter(PendingAdapter):
    slug = "itline"
    reason = "ITLine: сайт и условия доступа не проверены"
