import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.public import BuildItemIn

Status = Literal["sent", "received", "processing", "paid", "cancelled", "returned"]


class OrderIn(BaseModel):
    store_slug: str = Field(max_length=80)
    channel: Literal["whatsapp", "cart", "copy"]
    computers: int = Field(1, ge=1, le=500)
    company: bool = False
    items: list[BuildItemIn] = Field(min_length=1, max_length=40)


class OrderCreated(BaseModel):
    code: str
    total_kgs: Decimal


class EventIn(BaseModel):
    event: Literal["visit", "start", "auto", "product"]
    slug: str | None = Field(None, max_length=200)


class AdminOrder(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    store_name: str
    channel: str
    status: str
    status_at: datetime
    created_at: datetime
    computers: int
    company: bool
    lines: list[dict]
    total_kgs: Decimal
    paid_kgs: Decimal | None
    commission_percent: Decimal
    commission_kgs: Decimal
    note: str | None


class OrderPage(BaseModel):
    items: list[AdminOrder]
    total: int


class OrderPatch(BaseModel):
    status: Status
    paid_kgs: Decimal | None = Field(None, gt=0, le=1_000_000_000)
    note: str | None = Field(None, max_length=500)


class DayStat(BaseModel):
    day: date
    visits: int = 0
    orders: int = 0


class StoreStat(BaseModel):
    store_name: str
    orders: int
    paid: int
    paid_kgs: Decimal
    commission_kgs: Decimal


class Popular(BaseModel):
    name: str
    count: int


class Stats(BaseModel):
    visits: int
    started: int
    auto: int
    builds_saved: int
    orders: int
    orders_kgs: Decimal
    paid: int
    paid_kgs: Decimal
    commission_kgs: Decimal
    days: list[DayStat]
    stores: list[StoreStat]
    viewed: list[Popular]
    ordered: list[Popular]
