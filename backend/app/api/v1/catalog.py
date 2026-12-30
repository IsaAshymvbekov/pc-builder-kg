from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.catalog.registry import BUILD_CATEGORIES, CATEGORIES, MULTIPLE_CATEGORIES, REQUIRED_CATEGORIES
from app.core.errors import Invalid, NotFound
from app.db.session import get_db
from app.repositories.catalog import CatalogRepository
from app.schemas.public import (
    CategoryOut,
    Facets,
    HistoryPoint,
    HistorySeries,
    Meta,
    OfferOut,
    ProductDetail,
    ProductPage,
    StoreOut,
)
from app.services import presenter

router = APIRouter(tags=["catalog"])
DB = Annotated[Session, Depends(get_db)]
RESERVED = {"category", "brand", "q", "price_min", "price_max", "available", "sort", "page", "page_size"}


def _categories(repo) -> list[CategoryOut]:
    return [CategoryOut(slug=c, name=CATEGORIES[c], count=n, in_builder=c in BUILD_CATEGORIES,
                        required=c in REQUIRED_CATEGORIES, multiple=c in MULTIPLE_CATEGORIES)
            for c, n in repo.category_counts().items()]


@router.get("/meta", response_model=Meta)
def meta(db: DB):
    repo = CatalogRepository(db)
    return Meta(demo_mode=repo.has_demo(), categories=_categories(repo))


@router.get("/categories", response_model=list[CategoryOut])
def categories(db: DB):
    return _categories(CatalogRepository(db))


@router.get("/categories/{slug}/facets", response_model=Facets)
def facets(slug: str, db: DB):
    if slug not in CATEGORIES:
        raise NotFound("Категория не найдена")
    return CatalogRepository(db).facets(slug)


@router.get("/stores", response_model=list[StoreOut])
def stores(db: DB):
    return [StoreOut.model_validate(s, from_attributes=True) for s in CatalogRepository(db).stores()
            if s.status != "disabled"]


@router.get("/products", response_model=ProductPage,
            description="Характеристики фильтруются по ключу: socket=AM5, cores_min=6, length_mm_max=300")
def products(
    request: Request, db: DB,
    category: str | None = None,
    brand: Annotated[list[str], Query()] = [],  # noqa: B006
    q: Annotated[str | None, Query(max_length=120)] = None,
    price_min: Annotated[Decimal | None, Query(ge=0)] = None,
    price_max: Annotated[Decimal | None, Query(ge=0)] = None,
    available: bool = False,
    sort: Literal["top", "price_asc", "price_desc", "name", "new"] = "top",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=60)] = 24,
):
    if category and category not in CATEGORIES:
        raise NotFound("Категория не найдена")
    specs = {k: request.query_params.getlist(k) for k in request.query_params if k not in RESERVED}
    if specs and not category:
        raise Invalid("Фильтры по характеристикам работают внутри категории")
    repo = CatalogRepository(db)
    rows, total = repo.list_products(
        category=category, brands=brand, q=q, specs=specs, price_min=price_min, price_max=price_max,
        available=available, sort=sort, page=page, page_size=page_size)
    return ProductPage(items=presenter.cards(repo, rows), total=total, page=page, page_size=page_size)


@router.get("/search", response_model=ProductPage)
def search(db: DB, q: Annotated[str, Query(min_length=2, max_length=120)],
           limit: Annotated[int, Query(ge=1, le=20)] = 8):
    repo = CatalogRepository(db)
    rows, total = repo.list_products(q=q, page_size=limit)
    return ProductPage(items=presenter.cards(repo, rows), total=total, page=1, page_size=limit)


def _product(repo, ref):
    product = repo.get_product(ref)
    if not product:
        raise NotFound("Товар не найден")
    return product


@router.get("/products/{ref}", response_model=ProductDetail)
def product(ref: str, db: DB):
    repo = CatalogRepository(db)
    return presenter.detail(repo, _product(repo, ref))


@router.get("/products/{ref}/offers", response_model=list[OfferOut])
def offers(ref: str, db: DB):
    repo = CatalogRepository(db)
    p = _product(repo, ref)
    return [presenter.offer_out(o) for o in repo.offers_for([p.id]).get(p.id, [])]


@router.get("/products/{ref}/price-history", response_model=list[HistorySeries])
def price_history(ref: str, db: DB, days: Annotated[int, Query(ge=1, le=730)] = 90):
    repo = CatalogRepository(db)
    return [HistorySeries(store_name=o.store.name, offer_id=o.id, points=[
        HistoryPoint(at=h.recorded_at, price_kgs=h.price_kgs, availability=h.availability_status) for h in points])
        for o, points in repo.history(_product(repo, ref).id, days) if points]
