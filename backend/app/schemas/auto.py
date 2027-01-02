import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.public import Evaluation, ProductCard


class AutoBuildIn(BaseModel):
    budget_kgs: Decimal = Field(ge=5_000, le=5_000_000, decimal_places=2)
    purpose: Literal["gaming", "competitive", "workstation", "programming", "ai", "office"] = "gaming"
    resolution: Literal["1080p", "1440p", "4k"] = "1080p"
    cpu_brand: Literal["AMD", "Intel"] | None = None
    gpu_brand: Literal["NVIDIA", "AMD", "Intel"] | None = None
    upgradable: bool = Field(False, description="Предпочесть платформу, где процессор можно будет заменить")
    used: bool = Field(False, description="Рассматривать и б/у детали")
    monitor: bool = Field(False, description="Включить монитор в тот же бюджет")
    refresh_rate: Literal[75, 100, 144, 180, 240] | None = Field(None, description="Частота монитора не ниже, Гц")
    store_slug: str | None = Field(None, max_length=80, description="Собрать целиком из одного магазина")


class AutoPart(BaseModel):
    product_id: uuid.UUID
    offer_id: uuid.UUID | None
    quantity: int
    reason: str


class AutoPlan(BaseModel):
    style: str
    title: str
    summary: str
    parts: list[AutoPart]
    evaluation: Evaluation


class AutoBuildOut(BaseModel):
    plans: list[AutoPlan]
    closest: AutoPlan | None = Field(None, description="Если в бюджет ничего не помещается")
    problem: str | None = None
    advice: list[str]


class ShowcaseBuild(BaseModel):
    title: str
    budget_kgs: Decimal | None
    resolution: str
    plan: AutoPlan


class Showcase(BaseModel):
    builds: list[ShowcaseBuild]
    gpus: list[ProductCard]
    cpus: list[ProductCard]
