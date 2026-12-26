from app.integrations.pending import PendingAdapter


class KivanoAdapter(PendingAdapter):
    slug = "kivano"
    reason = ("Kivano: robots.txt каталог не закрывает, но условия использования и структура страниц "
              "не проверены")
