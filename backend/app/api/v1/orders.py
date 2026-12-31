import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import admin, editor
from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.models import Order, User
from app.schemas.orders import (
    AdminOrder,
    EventIn,
    OrderCreated,
    OrderIn,
    OrderPage,
    OrderPatch,
    Stats,
    Status,
)
from app.services.audit import audit
from app.services.orders import OrderService, StatsService

DB = Annotated[Session, Depends(get_db)]
public = APIRouter(tags=["orders"])
private = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(editor)])


@public.post("/orders", response_model=OrderCreated, status_code=201, dependencies=[Depends(rate_limit("order", 60))],
             summary="Номер для заказа, который покупатель отправляет в магазин")
def create(data: OrderIn, db: DB):
    return OrderService(db).create(data)


@public.post("/events", status_code=204, dependencies=[Depends(rate_limit("event", 1200))],
             summary="Счётчик посещений без данных о посетителе")
def event(data: EventIn, db: DB):
    StatsService(db).hit(data.event, data.slug)
    return Response(status_code=204)


def _out(o: Order) -> AdminOrder:
    return AdminOrder.model_validate({**{k: getattr(o, k) for k in AdminOrder.model_fields if k != "store_name"},
                                      "store_name": o.store.name})


@private.get("/orders", response_model=OrderPage)
def orders(db: DB, status: Status | None = None, q: Annotated[str | None, Query(max_length=40)] = None,
           page: Annotated[int, Query(ge=1)] = 1):
    items, total = OrderService(db).page(status, q, page)
    return OrderPage(items=[_out(o) for o in items], total=total)


@private.get("/orders.csv")
def export(db: DB, _: Annotated[User, Depends(admin)]):
    return Response(OrderService(db).export(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="orders.csv"'})


@private.patch("/orders/{order_id}", response_model=AdminOrder)
def patch(order_id: uuid.UUID, data: OrderPatch, db: DB, user: Annotated[User, Depends(admin)]):
    service = OrderService(db)
    order = service.get(order_id)
    service.patch(order, data)
    audit(db, user, "order.update", "order", order.id, status=data.status,
          paid_kgs=str(data.paid_kgs) if data.paid_kgs else None)
    db.commit()
    return _out(order)


@private.get("/stats", response_model=Stats)
def stats(db: DB, days: Annotated[int, Query(ge=1, le=366)] = 30):
    return StatsService(db).stats(days)
