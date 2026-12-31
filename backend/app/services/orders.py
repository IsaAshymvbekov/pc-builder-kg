"""Orders handed to shops, and daily counters of what happens on the site."""
import csv
import io
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from app.core.errors import Invalid, NotFound
from app.models import Build, Order, Product, SiteCounter, Store
from app.schemas.orders import DayStat, OrderIn, OrderPatch, Popular, Stats, StoreStat
from app.services.builds import BuildService

LOCAL = ZoneInfo("Asia/Bishkek")
STATUS_NAMES = {"sent": "Отправлен", "received": "Получен", "processing": "Обработан", "paid": "Оплачен",
                "cancelled": "Отменён", "returned": "Возврат"}


def today() -> date:
    return datetime.now(LOCAL).date()


def _start(day: date) -> datetime:
    return datetime.combine(day, time(), LOCAL).astimezone(UTC)


class OrderService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: OrderIn) -> Order:
        """Prices are read here, never taken from the browser."""
        store = self.db.scalar(select(Store).where(Store.slug == data.store_slug, Store.status == "active"))
        if not store:
            raise NotFound("Магазин не найден")
        found = [x for x in BuildService(self.db).evaluate_items(data.items).lines
                 if x.offer and x.offer.store_slug == store.slug]
        if not found:
            raise Invalid(f"В сборке нет деталей из магазина {store.name}")
        order = Order(
            store=store, channel=data.channel, computers=data.computers, company=data.company,
            lines=[{"product_id": str(x.product.id), "name": x.product.name, "category": x.product.category,
                    "quantity": x.quantity, "price_kgs": str(x.offer.price_kgs), "url": x.offer.product_url}
                   for x in found],
            total_kgs=sum(x.line_total_kgs for x in found) * data.computers,
            commission_percent=store.commission_percent)
        self.db.add(order)
        self.db.commit()
        self.db.refresh(order)
        return order

    def get(self, order_id) -> Order:
        order = self.db.get(Order, order_id, with_for_update=True)
        if not order:
            raise NotFound("Заказ не найден")
        return order

    def patch(self, order: Order, data: OrderPatch) -> None:
        if data.status == "paid":
            if data.paid_kgs is None:
                raise Invalid("Укажите сумму, которую оплатил покупатель")
            order.paid_kgs = data.paid_kgs
        if data.status != order.status:
            order.status, order.status_at = data.status, datetime.now(UTC)
        order.note = (data.note or "").strip() or None

    def _query(self, status=None, q=None):
        query = select(Order)
        if status:
            query = query.where(Order.status == status)
        if q:
            digits = "".join(c for c in q if c.isdigit())[-9:]
            query = query.where(Order.number == int(digits or 0))
        return query

    def page(self, status, q, page: int, size=30) -> tuple[list[Order], int]:
        query = self._query(status, q)
        total = self.db.scalar(select(func.count()).select_from(query.subquery()))
        return list(self.db.scalars(query.options(joinedload(Order.store)).order_by(Order.number.desc())
                                    .offset((page - 1) * size).limit(size))), total

    def export(self) -> str:
        """For checking against the shop's own books."""
        # A name that starts like a formula would run in the reader's spreadsheet.
        safe = lambda v: f"'{v}" if str(v or "")[:1] in "=+-@\t\r" and v else v  # noqa: E731
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(["Номер", "Дата", "Магазин", "Статус", "Дата статуса", "Состав", "Компьютеров",
                        "Примерная сумма", "Оплачено", "Комиссия, %", "Комиссия, сом", "Заметка"])
        for o in self.db.scalars(select(Order).options(joinedload(Order.store)).order_by(Order.number)):
            sheet.writerow([o.code, f"{o.created_at.astimezone(LOCAL):%d.%m.%Y %H:%M}", safe(o.store.name),
                            STATUS_NAMES[o.status], f"{o.status_at.astimezone(LOCAL):%d.%m.%Y}",
                            safe("; ".join(f"{x['name']} x{x['quantity']}" for x in o.lines)), o.computers,
                            o.total_kgs, o.paid_kgs or "", o.commission_percent, o.commission_kgs, safe(o.note or "")])
        return "\ufeff" + out.getvalue()


class StatsService:
    def __init__(self, db: Session):
        self.db = db

    def hit(self, event: str, slug: str | None = None) -> None:
        key = ""
        if event == "product":
            if not slug or not self.db.scalar(select(Product.id).where(Product.slug == slug)):
                return
            key = slug
        row = insert(SiteCounter).values(day=today(), event=event, key=key, count=1)
        self.db.execute(row.on_conflict_do_update(index_elements=["day", "event", "key"],
                                                  set_={"count": SiteCounter.count + 1}))
        self.db.commit()

    def stats(self, days: int) -> Stats:
        first = today() - timedelta(days=days - 1)
        counts = dict(self.db.execute(select(SiteCounter.event, func.sum(SiteCounter.count))
                                      .where(SiteCounter.day >= first).group_by(SiteCounter.event)).all())
        by_day = {first + timedelta(days=n): DayStat(day=first + timedelta(days=n)) for n in range(days)}
        for day, count in self.db.execute(select(SiteCounter.day, SiteCounter.count).where(
                SiteCounter.day >= first, SiteCounter.event == "visit")):
            if day in by_day:
                by_day[day].visits = count
        orders = list(self.db.scalars(select(Order).options(joinedload(Order.store))
                                      .where(Order.created_at >= _start(first))))
        per_store, parts = defaultdict(list), Counter()
        for o in orders:
            if stat := by_day.get(o.created_at.astimezone(LOCAL).date()):
                stat.orders += 1
            per_store[o.store.name].append(o)
            for x in o.lines:
                parts[x["name"]] += x["quantity"] * o.computers
        paid = [o for o in orders if o.status == "paid"]
        views = self.db.execute(select(Product, func.sum(SiteCounter.count))
                                .join(SiteCounter, SiteCounter.key == Product.slug)
                                .where(SiteCounter.event == "product", SiteCounter.day >= first)
                                .group_by(Product.id)
                                .order_by(func.sum(SiteCounter.count).desc(), Product.slug).limit(10))
        money = lambda rows, field: sum((getattr(o, field) for o in rows), Decimal(0))  # noqa: E731
        return Stats(
            visits=counts.get("visit", 0), started=counts.get("start", 0), auto=counts.get("auto", 0),
            builds_saved=self.db.scalar(select(func.count(Build.id)).where(Build.created_at >= _start(first))),
            orders=len(orders), orders_kgs=money(orders, "total_kgs"), paid=len(paid),
            paid_kgs=money(paid, "paid_kgs"), commission_kgs=money(paid, "commission_kgs"),
            days=list(by_day.values()),
            stores=sorted((StoreStat(
                store_name=name, orders=len(rows), paid=len(done := [o for o in rows if o.status == "paid"]),
                paid_kgs=money(done, "paid_kgs"), commission_kgs=money(done, "commission_kgs"))
                for name, rows in per_store.items()), key=lambda s: (-s.paid_kgs, -s.orders)),
            viewed=[Popular(name=p.name, count=n) for p, n in views],
            ordered=[Popular(name=name, count=n) for name, n in parts.most_common(10)])
