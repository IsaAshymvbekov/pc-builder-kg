"""Product = what a thing IS. ProductOffer = what one store SAYS about it.

A product never carries a price or stock. An offer may exist without a product: that is the
review queue, not an error.
"""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, Money, TimestampMixin

STORE_STATUSES = ("active", "pending_verification", "disabled", "error")
AVAILABILITY = ("in_stock", "on_order", "out_of_stock", "unknown")
CONDITIONS = ("new", "used", "refurbished")
MATCH_STATUSES = ("matched", "needs_review", "rejected")
SPEC_SOURCES = ("manufacturer", "manual", "store", "demo")


def one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Store(IdMixin, TimestampMixin, Base):
    __tablename__ = "stores"
    __table_args__ = (
        CheckConstraint(one_of("status", STORE_STATUSES), name="status"),
        CheckConstraint("fresh_hours > 0 AND stale_hours > fresh_hours", name="freshness"),
        CheckConstraint("sync_interval_minutes >= 15", name="interval"),
        CheckConstraint("commission_percent BETWEEN 0 AND 30", name="commission"),
        CheckConstraint("whatsapp ~ '^[0-9]{9,15}$'", name="whatsapp"),
    )
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    website_url: Mapped[str | None] = mapped_column(Text)
    logo_url: Mapped[str | None] = mapped_column(Text)
    # International format, digits only. Where a finished build can be sent as an order.
    whatsapp: Mapped[str | None] = mapped_column(String(15))
    # Agreed share of a confirmed sale. Must never influence what the site shows or in what order.
    commission_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(30), default="pending_verification")
    status_note: Mapped[str | None] = mapped_column(Text)
    # Key into integrations.registry. Nothing else in the system knows which store is which.
    integration_type: Mapped[str] = mapped_column(String(40), default="manual")
    integration_config: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))
    sync_interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    fresh_hours: Mapped[int] = mapped_column(Integer, default=6)
    stale_hours: Mapped[int] = mapped_column(Integer, default=24)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    last_sync_at: Mapped[datetime | None]


class Product(IdMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        Index("uq_products_gtin", "gtin", "is_demo", unique=True,
              postgresql_where=text("gtin IS NOT NULL AND merged_into_id IS NULL")),
        Index("uq_products_brand_mpn", text("lower(brand)"), "mpn_normalized", "is_demo", unique=True,
              postgresql_where=text("mpn_normalized IS NOT NULL AND merged_into_id IS NULL")),
        Index("ix_products_category_brand", "category", "brand"),
        Index("ix_products_model_key", "category", "model_key"),
        Index("ix_products_name_trgm", "normalized_name", postgresql_using="gin",
              postgresql_ops={"normalized_name": "gin_trgm_ops"}),
        CheckConstraint("merged_into_id IS NULL OR merged_into_id <> id", name="not_self_merged"),
    )
    category: Mapped[str] = mapped_column(String(30))
    brand: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(260), unique=True)
    normalized_name: Mapped[str] = mapped_column(String(320))
    model_key: Mapped[str] = mapped_column(String(240))
    manufacturer_part_number: Mapped[str | None] = mapped_column(String(80))
    mpn_normalized: Mapped[str | None] = mapped_column(String(80))
    gtin: Mapped[str | None] = mapped_column(String(14))
    description: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Merged duplicates stay as redirects, so old links and saved builds keep working.
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"))

    specs: Mapped[list["ProductSpecification"]] = relationship(cascade="all, delete-orphan")
    offers: Mapped[list["ProductOffer"]] = relationship(back_populates="product")

    @property
    def name(self) -> str:
        return f"{self.brand} {self.model}"


class ProductSpecification(IdMixin, Base):
    """One normalized fact per row. No row means "we don't know", never "it's fine"."""

    __tablename__ = "product_specifications"
    __table_args__ = (
        Index("uq_product_specifications_product_key", "product_id", "key", unique=True),
        Index("ix_product_specifications_key_text", "key", "value_text"),
        Index("ix_product_specifications_key_num", "key", "value_num"),
        Index("ix_product_specifications_value_list", "value_list", postgresql_using="gin"),
        CheckConstraint("num_nonnulls(value_text, value_num, value_bool, value_list) = 1", name="one_value"),
        CheckConstraint(one_of("source", SPEC_SOURCES), name="source"),
    )
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(50))
    value_text: Mapped[str | None] = mapped_column(String(200))
    value_num: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    value_bool: Mapped[bool | None]
    value_list: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    source: Mapped[str] = mapped_column(String(20), default="store")
    source_url: Mapped[str | None] = mapped_column(Text)

    @property
    def value(self):
        if self.value_num is not None:
            n = self.value_num
            return int(n) if n == int(n) else float(n)  # Decimal from the database, plain number before that
        for v in (self.value_text, self.value_bool, self.value_list):
            if v is not None:
                return v
        return None


class ProductOffer(IdMixin, TimestampMixin, Base):
    __tablename__ = "product_offers"
    __table_args__ = (
        Index("uq_product_offers_store_external", "store_id", "external_product_id", unique=True),
        Index("ix_product_offers_product_price", "product_id", "price_kgs"),
        Index("ix_product_offers_match_status", "match_status"),
        CheckConstraint("price_kgs > 0", name="price_positive"),
        CheckConstraint(one_of("availability_status", AVAILABILITY), name="availability"),
        CheckConstraint(one_of("condition", CONDITIONS), name="condition"),
        CheckConstraint(one_of("match_status", MATCH_STATUSES), name="match_status"),
        CheckConstraint("(match_status = 'matched') = (product_id IS NOT NULL)", name="matched_has_product"),
    )
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"))
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"))
    external_product_id: Mapped[str] = mapped_column(String(160))
    # The store's own article. Meaningless outside that store, so never used for matching.
    external_sku: Mapped[str | None] = mapped_column(String(160))

    # What the store actually published, kept so matching can be re-run and audited.
    raw_title: Mapped[str] = mapped_column(Text)
    raw_data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))
    product_url: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)

    condition: Mapped[str] = mapped_column(String(20), default="new")
    price_kgs: Mapped[Decimal] = mapped_column(Money)
    old_price_kgs: Mapped[Decimal | None] = mapped_column(Money)
    availability_status: Mapped[str] = mapped_column(String(20), default="unknown")
    last_seen_at: Mapped[datetime | None]
    last_checked_at: Mapped[datetime | None]
    missed_checks: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    match_status: Mapped[str] = mapped_column(String(20), default="needs_review")
    match_method: Mapped[str | None] = mapped_column(String(30))
    match_reason: Mapped[str | None] = mapped_column(Text)

    product: Mapped[Product | None] = relationship(back_populates="offers")
    store: Mapped[Store] = relationship()
    history: Mapped[list["PriceHistory"]] = relationship(cascade="all, delete-orphan")
    candidates: Mapped[list["MatchCandidate"]] = relationship(cascade="all, delete-orphan")


class MatchCandidate(IdMixin, Base):
    __tablename__ = "match_candidates"
    __table_args__ = (Index("uq_match_candidates_offer_product", "offer_id", "product_id", unique=True),)
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_offers.id", ondelete="CASCADE"))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    score: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    reason: Mapped[str] = mapped_column(Text)
    product: Mapped[Product] = relationship()


class PriceHistory(IdMixin, Base):
    __tablename__ = "price_history"
    __table_args__ = (Index("ix_price_history_offer_recorded", "offer_id", "recorded_at"),)
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_offers.id", ondelete="CASCADE"))
    price_kgs: Mapped[Decimal] = mapped_column(Money)
    availability_status: Mapped[str] = mapped_column(String(20))
    recorded_at: Mapped[datetime]


class CpuMotherboardSupport(IdMixin, Base):
    """A line of the motherboard maker's CPU support list. Outranks the chipset-level table."""

    __tablename__ = "cpu_motherboard_support"
    __table_args__ = (Index("uq_cpu_motherboard_support_pair", "motherboard_id", "cpu_id", unique=True),)
    motherboard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    cpu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    supported: Mapped[bool]
    min_bios_version: Mapped[str | None] = mapped_column(String(60))
    source_url: Mapped[str | None] = mapped_column(Text)
