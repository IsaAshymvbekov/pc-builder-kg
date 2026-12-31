import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class MeOut(BaseModel):
    email: str
    role: str


class Dashboard(BaseModel):
    products: int
    offers: int
    active_stores: int
    fresh: int
    aging: int
    stale: int
    needs_review: int
    errors_7d: int
    last_sync_at: datetime | None


class AdminStore(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    slug: str
    name: str
    website_url: str | None
    whatsapp: str | None
    commission_percent: Decimal
    status: str
    status_note: str | None
    integration_type: str
    integration_config: dict[str, Any]
    sync_interval_minutes: int
    fresh_hours: int
    stale_hours: int
    is_demo: bool
    last_sync_at: datetime | None


class StoreIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,80}$")
    name: str = Field(min_length=1, max_length=120)
    website_url: str | None = Field(None, pattern=r"^https?://")


class StorePatch(BaseModel):
    status: Literal["active", "pending_verification", "disabled"] | None = None
    whatsapp: str | None = Field(None, pattern=r"^\d{9,15}$")
    commission_percent: Decimal | None = Field(None, ge=0, le=30, decimal_places=2)
    integration_type: str | None = None
    integration_config: dict[str, Any] | None = None
    sync_interval_minutes: int | None = Field(None, ge=15, le=10080)
    fresh_hours: int | None = Field(None, ge=1, le=720)
    stale_hours: int | None = Field(None, ge=2, le=1440)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    store_name: str
    source: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    products_found: int
    products_created: int
    offers_created: int
    offers_updated: int
    sent_to_review: int
    errors_count: int
    note: str | None


class RunErrorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    error_type: str
    message: str
    source_url: str | None
    created_at: datetime


class CandidateOut(BaseModel):
    product_id: uuid.UUID
    name: str
    slug: str
    score: Decimal
    reason: str


class ReviewItem(BaseModel):
    offer_id: uuid.UUID
    store_name: str
    raw_title: str
    category: str | None
    brand: str | None
    model: str | None
    mpn: str | None
    gtin: str | None
    price_kgs: Decimal
    product_url: str | None
    reason: str | None
    candidates: list[CandidateOut]


class ResolveIn(BaseModel):
    action: Literal["match", "create", "reject", "unlink"]
    product_id: uuid.UUID | None = None
    category: str | None = None
    brand: str | None = Field(None, max_length=80)
    model: str | None = Field(None, max_length=200)
    mpn: str | None = Field(None, max_length=80)


class AdminOffer(BaseModel):
    id: uuid.UUID
    product_name: str | None
    product_slug: str | None
    raw_title: str
    store_name: str
    price_kgs: Decimal
    availability: str
    freshness: str
    last_checked_at: datetime | None
    is_hidden: bool
    match_status: str
    match_method: str | None


class SpecsIn(BaseModel):
    specs: dict[str, Any] = Field(description="null удаляет значение")
    source: Literal["manual", "manufacturer"] = "manual"
    source_url: str | None = Field(None, pattern=r"^https?://")


class SpecDef(BaseModel):
    key: str
    label: str
    unit: str
    kind: str
    critical: bool


class CpuSupportIn(BaseModel):
    cpu_id: uuid.UUID
    supported: bool
    min_bios_version: str | None = Field(None, max_length=60)
    source_url: str = Field(pattern=r"^https?://")


class CpuSupportOut(BaseModel):
    cpu_id: uuid.UUID
    cpu_name: str
    supported: bool
    min_bios_version: str | None
    source_url: str | None


class MergeIn(BaseModel):
    into_product_id: uuid.UUID


class HiddenIn(BaseModel):
    hidden: bool


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: str
    details: dict[str, Any]
    created_at: datetime
