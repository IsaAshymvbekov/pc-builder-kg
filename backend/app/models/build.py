import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, TimestampMixin
from app.models.catalog import Product


class Build(IdMixin, TimestampMixin, Base):
    __tablename__ = "builds"
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(120))
    budget_kgs: Mapped[Decimal | None] = mapped_column(Money)
    purpose: Mapped[str | None] = mapped_column(String(40))
    total_price_kgs: Mapped[Decimal] = mapped_column(Money)
    share_token: Mapped[str] = mapped_column(String(64), unique=True)  # read-only
    edit_token_hash: Mapped[str] = mapped_column(String(64))           # shown to the author once
    items: Mapped[list["BuildItem"]] = relationship(cascade="all, delete-orphan")


class BuildItem(IdMixin, Base):
    __tablename__ = "build_items"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 16", name="quantity"),
        Index("uq_build_items_build_product", "build_id", "product_id", unique=True),
    )
    build_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("builds.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    # NULL means "follow the cheapest valid offer"
    offer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("product_offers.id", ondelete="SET NULL"))
    category: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    selected_price_kgs: Mapped[Decimal | None] = mapped_column(Money)
    product: Mapped[Product] = relationship()
