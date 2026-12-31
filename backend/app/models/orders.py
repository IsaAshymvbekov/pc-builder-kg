import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Integer, Numeric, Sequence, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, TimestampMixin
from app.models.catalog import Store, one_of

ORDER_STATUSES = ("sent", "received", "processing", "paid", "cancelled", "returned")
ORDER_CHANNELS = ("whatsapp", "cart", "copy")
order_number = Sequence("order_number_seq", metadata=Base.metadata)


class Order(IdMixin, TimestampMixin, Base):
    """A build handed to a shop. "sent" means only that the buyer pressed the button: the shop has not confirmed it.
    No names or phones: the buyer talks to the shop directly."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(one_of("status", ORDER_STATUSES), name="status"),
        CheckConstraint(one_of("channel", ORDER_CHANNELS), name="channel"),
        CheckConstraint("status <> 'paid' OR paid_kgs IS NOT NULL", name="paid_sum"),
    )
    number: Mapped[int] = mapped_column(Integer, order_number, server_default=order_number.next_value(), unique=True)
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="sent")
    status_at: Mapped[datetime] = mapped_column(server_default=func.now())
    computers: Mapped[int] = mapped_column(Integer, default=1)
    company: Mapped[bool] = mapped_column(Boolean, default=False)
    # A copy, not references: the order must read the same after prices change or products merge.
    lines: Mapped[list] = mapped_column(JSONB)
    total_kgs: Mapped[Decimal] = mapped_column(Money)            # our estimate for all computers
    paid_kgs: Mapped[Decimal | None] = mapped_column(Money)      # what the shop says was paid
    commission_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))  # as agreed on the day of the order
    note: Mapped[str | None] = mapped_column(Text)
    store: Mapped[Store] = relationship()

    @property
    def code(self) -> str:
        return f"PCBG-{self.number:06d}"

    @property
    def commission_kgs(self) -> Decimal:
        if self.status != "paid":
            return Decimal(0)
        return (self.paid_kgs * self.commission_percent / 100).quantize(Decimal("0.01"))


class SiteCounter(Base):
    """Daily totals. Nothing about who the visitor was."""

    __tablename__ = "site_counters"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    event: Mapped[str] = mapped_column(String(20), primary_key=True)
    key: Mapped[str] = mapped_column(String(200), primary_key=True, default="")
    count: Mapped[int] = mapped_column(Integer, default=0)
