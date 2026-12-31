import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import COOKIE, admin, current_user, editor
from app.catalog.registry import SPECS
from app.core.config import get_settings
from app.core.errors import Conflict, Invalid, NotFound, Unauthorized
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.integrations.feed.adapter import FeedAdapter
from app.integrations.registry import build_adapter
from app.models import AdminAuditLog, ParserError, ParserRun, ProductOffer, Store, User
from app.schemas.admin import (
    AdminOffer,
    AdminStore,
    AuditOut,
    CpuSupportIn,
    CpuSupportOut,
    Dashboard,
    HiddenIn,
    LoginIn,
    MeOut,
    MergeIn,
    ResolveIn,
    ReviewItem,
    RunErrorOut,
    RunOut,
    SpecDef,
    SpecsIn,
    StoreIn,
    StorePatch,
)
from app.services.admin import AdminService
from app.services.audit import audit
from app.services.offers import OfferService
from app.services.products import ProductService
from app.services.sync import SyncService

DB = Annotated[Session, Depends(get_db)]
Editor = Annotated[User, Depends(editor)]
Admin = Annotated[User, Depends(admin)]
Page = Annotated[int, Query(ge=1)]
log = logging.getLogger(__name__)
MAX_UPLOAD = 20 * 1024 * 1024

auth = APIRouter(prefix="/auth", tags=["auth"])


@auth.post("/login", response_model=MeOut, dependencies=[Depends(rate_limit("login", 10))])
def login(data: LoginIn, response: Response, db: DB):
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if not verify_password(data.password, user.password_hash if user else None):
        raise Unauthorized("Неверная почта или пароль")
    s = get_settings()
    response.set_cookie(COOKIE, create_access_token(str(user.id)), max_age=s.access_token_minutes * 60,
                        httponly=True, secure=s.is_production, samesite="strict")
    return MeOut(email=user.email, role=user.role)


@auth.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE)


@auth.get("/me", response_model=MeOut)
def me(user: Annotated[User, Depends(current_user)]):
    return MeOut(email=user.email, role=user.role)


router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(editor)])


class ReviewPage(BaseModel):
    items: list[ReviewItem]
    total: int


class OfferPage(BaseModel):
    items: list[AdminOffer]
    total: int


@router.get("/dashboard", response_model=Dashboard)
def dashboard(db: DB):
    return AdminService(db).dashboard()


# --- stores and synchronisation ---

@router.get("/stores", response_model=list[AdminStore])
def stores(db: DB):
    return list(db.scalars(select(Store).order_by(Store.name)))


@router.post("/stores", response_model=AdminStore, status_code=201)
def create_store(data: StoreIn, db: DB, user: Admin):
    store = Store(**data.model_dump(), integration_type="manual", integration_config={}, status="active")
    db.add(store)
    try:
        db.flush()
    except IntegrityError:
        raise Conflict("Магазин с таким адресом уже есть") from None
    audit(db, user, "store.create", "store", store.id, name=store.name)
    db.commit()
    db.refresh(store)
    return store


@router.patch("/stores/{store_id}", response_model=AdminStore)
def patch_store(store_id: uuid.UUID, data: StorePatch, db: DB, user: Admin):
    service = AdminService(db)
    store, changes = service.store(store_id), data.model_dump(exclude_none=True)
    service.patch_store(store, changes)
    audit(db, user, "store.update", "store", store.id, **data.model_dump(exclude_none=True, mode="json"))
    db.commit()
    return store


@router.get("/stores/{store_id}/health")
def store_health(store_id: uuid.UUID, db: DB):
    store = AdminService(db).store(store_id)
    h = build_adapter(store.integration_type, store.integration_config).health_check()
    return {"ok": h.ok, "message": h.message, "checked_at": h.checked_at}


@router.post("/stores/{store_id}/sync", status_code=202)
def sync_store(store_id: uuid.UUID, db: DB, user: Admin):
    from app.tasks.celery_app import sync_store as task

    store = AdminService(db).store(store_id)
    if store.integration_type == "manual":
        raise Conflict("У ручного магазина нет источника: загрузите файл")
    try:
        task.apply_async(args=[str(store.id), "admin"], retry=False)
    except Exception as e:
        log.exception("cannot queue sync store=%s", store.slug)
        raise Conflict("Очередь задач недоступна. Подробности: docker compose logs worker api") from e
    audit(db, user, "store.sync", "store", store.id)
    db.commit()
    return {"queued": True}


@router.post("/stores/{store_id}/import", response_model=RunOut)
async def import_file(store_id: uuid.UUID, db: DB, user: Editor, file: Annotated[UploadFile, File()],
                      full_snapshot: Annotated[bool, Form()] = False):
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise Invalid("Файл больше 20 МБ")
    ext = (file.filename or "").lower().rsplit(".", 1)[-1]
    if ext == "xls":
        raise Invalid("Старый формат .xls не поддерживается. Откройте файл в Excel и сохраните как .xlsx")
    fmt = {"xml": "yml", "yml": "yml", "xlsx": "xlsx"}.get(ext, "csv")

    def work():
        store = AdminService(db).store(store_id)
        adapter = FeedAdapter({**store.integration_config, "format": fmt}, content=content)
        run = SyncService(db).run(store, adapter, source=f"upload:{fmt}", full_snapshot=full_snapshot)
        audit(db, user, "store.import", "store", store.id, file=(file.filename or "")[:200], run=str(run.id))
        db.commit()
        return next(r for r in AdminService(db).runs(store.id) if r.id == run.id)

    return await run_in_threadpool(work)


@router.get("/parser-runs", response_model=list[RunOut])
def runs(db: DB, store_id: uuid.UUID | None = None, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    return AdminService(db).runs(store_id, limit)


@router.get("/parser-errors", response_model=list[RunErrorOut])
def errors(db: DB, run_id: uuid.UUID | None = None, limit: Annotated[int, Query(ge=1, le=500)] = 100):
    q = select(ParserError).join(ParserRun).order_by(ParserError.created_at.desc()).limit(limit)
    return list(db.scalars(q.where(ParserError.parser_run_id == run_id) if run_id else q))


# --- matching ---

@router.get("/products/review", response_model=ReviewPage)
def review(db: DB, page: Page = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20):
    items, total = AdminService(db).review(page, page_size)
    return ReviewPage(items=items, total=total)


@router.post("/offers/{offer_id}/resolve", status_code=204)
def resolve(offer_id: uuid.UUID, data: ResolveIn, db: DB, user: Editor):
    service = OfferService(db)
    if data.action == "match":
        if not data.product_id:
            raise Invalid("Выберите товар")
        offer = service.resolve_match(offer_id, data.product_id)
    elif data.action == "create":
        offer = service.resolve_create(offer_id, category=data.category, brand=data.brand, model=data.model,
                                       mpn=data.mpn)
    elif data.action == "reject":
        offer = service.reject(offer_id)
    else:
        offer = service.unlink(offer_id)
    audit(db, user, f"offer.{data.action}", "offer", offer.id, product_id=str(offer.product_id or ""),
          title=offer.raw_title)
    db.commit()


@router.get("/offers", response_model=OfferPage)
def offers(db: DB, freshness: Literal["fresh", "aging", "stale", "hidden"] | None = None, page: Page = 1,
           page_size: Annotated[int, Query(ge=1, le=100)] = 30):
    items, total = AdminService(db).offers(freshness, page, page_size)
    return OfferPage(items=items, total=total)


@router.put("/offers/{offer_id}/hidden", status_code=204)
def hide_offer(offer_id: uuid.UUID, data: HiddenIn, db: DB, user: Editor):
    offer = db.get(ProductOffer, offer_id)
    if not offer:
        raise NotFound("Предложение не найдено")
    offer.is_hidden = data.hidden
    audit(db, user, "offer.hide" if data.hidden else "offer.show", "offer", offer.id)
    db.commit()


# --- products ---

@router.get("/spec-schema", response_model=dict[str, list[SpecDef]])
def spec_schema():
    return {c: [SpecDef(key=s.key, label=s.label, unit=s.unit, kind=s.kind, critical=s.critical) for s in specs]
            for c, specs in SPECS.items()}


@router.put("/products/{product_id}/specs")
def update_specs(product_id: uuid.UUID, data: SpecsIn, db: DB, user: Editor):
    service = ProductService(db)
    product = service.get_live(product_id, lock=True)
    changed = service.set_specs(product, data.specs, data.source, data.source_url)
    audit(db, user, "product.specs", "product", product.id, changed=changed, source=data.source)
    db.commit()
    return {"changed": changed}


@router.get("/products/{motherboard_id}/cpu-support", response_model=list[CpuSupportOut])
def list_cpu_support(motherboard_id: uuid.UUID, db: DB):
    return AdminService(db).cpu_support(motherboard_id)


@router.put("/products/{motherboard_id}/cpu-support", status_code=204)
def cpu_support(motherboard_id: uuid.UUID, data: CpuSupportIn, db: DB, user: Editor):
    products = ProductService(db)
    mb, cpu = products.get_live(motherboard_id), products.get_live(data.cpu_id)
    AdminService(db).set_cpu_support(mb, cpu, data.supported, data.min_bios_version, data.source_url)
    audit(db, user, "product.cpu_support", "product", mb.id, cpu=str(cpu.id), supported=data.supported)
    db.commit()


@router.post("/products/{product_id}/merge", status_code=204)
def merge(product_id: uuid.UUID, data: MergeIn, db: DB, user: Admin):
    target = ProductService(db).merge(product_id, data.into_product_id)
    audit(db, user, "product.merge", "product", product_id, into=str(target.id))
    db.commit()


@router.get("/audit", response_model=list[AuditOut])
def audit_log(db: DB, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    return list(db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit)))
