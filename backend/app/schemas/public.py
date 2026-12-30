import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class StoreOut(BaseModel):
    slug: str
    name: str
    website_url: str | None
    whatsapp: str | None
    status: str
    status_note: str | None
    is_demo: bool
    last_sync_at: datetime | None


class OfferOut(BaseModel):
    id: uuid.UUID
    store_slug: str
    store_name: str
    price_kgs: Decimal
    old_price_kgs: Decimal | None
    availability: str
    condition: str
    freshness: Literal["fresh", "aging", "stale", "unknown"]
    last_checked_at: datetime | None
    product_url: str | None
    is_valid: bool = Field(description="Цена актуальна, товар новый и в наличии: можно складывать в итог")
    can_choose: bool = Field(description="Можно взять в сборку вручную: ещё и б/у с актуальной ценой")


class SpecOut(BaseModel):
    key: str
    label: str
    unit: str
    value: str | int | float | bool | list[str]
    source: str


class MissingSpec(BaseModel):
    key: str
    label: str


class ProductCard(BaseModel):
    id: uuid.UUID
    slug: str
    category: str
    brand: str
    model: str
    name: str
    image_urls: list[str] = Field(description="Фото из всех магазинов: если одно не открылось, берём следующее")
    is_demo: bool
    specs: list[SpecOut]
    best_offer: OfferOut | None = Field(description="Самое дешёвое актуальное предложение")
    offer_prices: list[Decimal] = Field(description="Актуальные цены по магазинам, по возрастанию")
    offers_total: int
    last_known: OfferOut | None = Field(description="Если актуальных нет: последняя известная цена")


class ProductDetail(ProductCard):
    description: str | None
    manufacturer_part_number: str | None
    gtin: str | None
    offers: list[OfferOut]
    missing_specs: list[MissingSpec] = Field(description="Чего не хватает для проверки совместимости")


class ProductPage(BaseModel):
    items: list[ProductCard]
    total: int
    page: int
    page_size: int


class FacetValue(BaseModel):
    value: str
    count: int


class SpecFacet(BaseModel):
    key: str
    label: str
    unit: str
    kind: str
    values: list[FacetValue] = []
    min: float | None = None
    max: float | None = None


class Facets(BaseModel):
    brands: list[FacetValue]
    price_min: Decimal | None
    price_max: Decimal | None
    specs: list[SpecFacet]


class CategoryOut(BaseModel):
    slug: str
    name: str
    count: int
    in_builder: bool
    required: bool
    multiple: bool


class Meta(BaseModel):
    demo_mode: bool
    categories: list[CategoryOut]


class HistoryPoint(BaseModel):
    at: datetime
    price_kgs: Decimal
    availability: str


class HistorySeries(BaseModel):
    store_name: str
    offer_id: uuid.UUID
    points: list[HistoryPoint]


# --- builds ---

class BuildItemIn(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(1, ge=1, le=16)
    offer_id: uuid.UUID | None = None


class BuildItemsIn(BaseModel):
    items: list[BuildItemIn] = Field(max_length=30)


class EvaluateIn(BuildItemsIn):
    computers: int = Field(1, ge=1, le=500, description="Сколько таких компьютеров. Влияет только на корзины")


class CandidatesIn(BuildItemsIn):
    category: str
    candidate_ids: list[uuid.UUID] = Field(max_length=60)


class BuildIn(BuildItemsIn):
    title: str = Field("Моя сборка", min_length=1, max_length=120)
    purpose: str | None = Field(None, max_length=40)
    budget_kgs: Decimal | None = Field(None, gt=0, max_digits=14, decimal_places=2)


class FindingOut(BaseModel):
    rule: str
    status: str
    severity: str
    title: str
    explanation: str
    affected: list[str]
    suggestion: str | None
    missing: list[str]


class CompatibilityOut(BaseModel):
    status: str
    findings: list[FindingOut]
    missing_categories: list[str]
    power: dict | None


class BuildLine(BaseModel):
    product: ProductCard
    quantity: int
    offer: OfferOut | None
    pinned: bool
    pin_lost: bool = Field(description="Выбранное предложение больше не действует, взято самое дешёвое")
    line_total_kgs: Decimal | None
    saved_price_kgs: Decimal | None = None


class StoreTotal(BaseModel):
    store_slug: str
    store_name: str
    offers: dict[uuid.UUID, uuid.UUID] = Field(description="Товар -> предложение этого магазина")
    cart_url: str | None = Field(description="Положить всё, что есть у магазина, в его корзину")
    covered: int
    total_kgs: Decimal


class Evaluation(BaseModel):
    lines: list[BuildLine]
    total_kgs: Decimal
    unpriced: int
    store_totals: list[StoreTotal]
    carts: dict[str, str] = Field(description="Магазин -> ссылка, которая кладёт его часть сборки в корзину")
    compatibility: CompatibilityOut


class CandidateVerdict(BaseModel):
    status: str
    reasons: list[str]


class BuildCreated(BaseModel):
    id: uuid.UUID
    share_token: str
    edit_token: str = Field(description="Показывается один раз. Нужен, чтобы изменить или удалить сборку")


class BuildOut(BaseModel):
    id: uuid.UUID
    title: str
    purpose: str | None
    budget_kgs: Decimal | None
    share_token: str
    saved_total_kgs: Decimal
    created_at: datetime
    updated_at: datetime
    evaluation: Evaluation
