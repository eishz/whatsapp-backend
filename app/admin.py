"""API admin mínima Piloto 001 — implementado por Aladín (F4).

Auth: header X-Admin-Token contra ADMIN_TOKEN de entorno, comparación
constante; sin token configurado, deniega todo (seguro por defecto).
Todo filtrado por tenant_id de la ruta.
"""
import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from . import catalog, orders
from .models import (Customer, HandoffRecord, MessageLog, Order, OrderItem,
                     OutboxMessage)

router = APIRouter(prefix="/admin/{tenant_id}", tags=["admin"])


def require_admin(x_admin_token: str = Header(default="")):
    expected = os.environ.get("ADMIN_TOKEN", "")
    if not expected or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=401, detail="não autorizado")


def _session(request: Request):
    factory = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        session.close()


class StatusIn(BaseModel):
    status: str


class ProductIn(BaseModel):
    sku: str
    name: str
    price_cents: int
    available: bool = True


class ProductPatch(BaseModel):
    price_cents: int | None = None
    available: bool | None = None
    name: str | None = None


def _order_dict(session, order):
    items = session.scalars(select(OrderItem).where(
        OrderItem.tenant_id == order.tenant_id,
        OrderItem.order_id == order.id)).all()
    return {"id": order.id, "status": order.status.value,
            "fulfillment": order.fulfillment, "address": order.address,
            "total_cents": order.total_cents,
            "customer_id": order.customer_id,
            "items": [{"product": i.product_name_snapshot,
                       "quantity": i.quantity,
                       "unit_price_cents": i.unit_price_cents,
                       "subtotal_cents": i.subtotal_cents} for i in items]}


@router.get("/orders", dependencies=[Depends(require_admin)])
def list_orders(tenant_id: str, session=Depends(_session)):
    rows = session.scalars(select(Order).where(
        Order.tenant_id == tenant_id).order_by(Order.id.desc())).all()
    return [_order_dict(session, o) for o in rows]


@router.get("/orders/{order_id}", dependencies=[Depends(require_admin)])
def get_order(tenant_id: str, order_id: int, session=Depends(_session)):
    order = session.scalar(select(Order).where(
        Order.tenant_id == tenant_id, Order.id == order_id))
    if order is None:
        raise HTTPException(404, "pedido não encontrado")
    return _order_dict(session, order)


@router.patch("/orders/{order_id}/status", dependencies=[Depends(require_admin)])
def patch_status(tenant_id: str, order_id: int, body: StatusIn,
                 session=Depends(_session)):
    try:
        order = orders.set_status(session, tenant_id, order_id, body.status)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if order is None:
        raise HTTPException(404, "pedido não encontrado")
    return _order_dict(session, order)


@router.get("/customers", dependencies=[Depends(require_admin)])
def list_customers(tenant_id: str, session=Depends(_session)):
    rows = session.scalars(select(Customer).where(
        Customer.tenant_id == tenant_id)).all()
    return [{"id": c.id, "phone": c.whatsapp_phone, "name": c.name} for c in rows]


@router.get("/menu", dependencies=[Depends(require_admin)])
def get_menu(tenant_id: str, session=Depends(_session)):
    return [{"id": p.id, "sku": p.sku, "name": p.name,
             "price_cents": p.price_cents, "available": p.available}
            for p in catalog.list_products(session, tenant_id, only_available=False)]


@router.post("/menu", dependencies=[Depends(require_admin)])
def create_product(tenant_id: str, body: ProductIn, session=Depends(_session)):
    try:
        p = catalog.create_product(session, tenant_id, body.sku, body.name,
                                   body.price_cents, available=body.available)
        session.commit()
    except ValueError as e:
        session.rollback()
        raise HTTPException(422, str(e))
    return {"id": p.id, "sku": p.sku, "name": p.name, "price_cents": p.price_cents}


@router.patch("/menu/{product_id}", dependencies=[Depends(require_admin)])
def patch_product(tenant_id: str, product_id: int, body: ProductPatch,
                  session=Depends(_session)):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    try:
        p = catalog.update_product(session, tenant_id, product_id, **fields)
    except ValueError as e:
        session.rollback()
        raise HTTPException(422, str(e))
    if p is None:
        raise HTTPException(404, "produto não encontrado")
    session.commit()
    return {"id": p.id, "name": p.name, "price_cents": p.price_cents,
            "available": p.available}


@router.get("/conversations", dependencies=[Depends(require_admin)])
def list_conversations(tenant_id: str, session=Depends(_session)):
    rows = session.scalars(select(MessageLog).where(
        MessageLog.tenant_id == tenant_id).order_by(MessageLog.id.desc())
        .limit(200)).all()
    return [{"phone": m.customer_phone, "direction": m.direction,
             "body": m.body} for m in rows]


@router.get("/handoffs", dependencies=[Depends(require_admin)])
def list_handoffs(tenant_id: str, session=Depends(_session)):
    rows = session.scalars(select(HandoffRecord).where(
        HandoffRecord.tenant_id == tenant_id,
        HandoffRecord.status == "open")).all()
    return [{"id": h.id, "phone": h.customer_phone, "reason": h.reason}
            for h in rows]


@router.get("/outbox", dependencies=[Depends(require_admin)])
def list_outbox(tenant_id: str, session=Depends(_session)):
    rows = session.scalars(select(OutboxMessage).where(
        OutboxMessage.tenant_id == tenant_id).order_by(OutboxMessage.id.desc())
        .limit(200)).all()
    return [{"id": o.id, "recipient": o.recipient, "kind": o.kind,
             "status": o.status, "order_id": o.order_id, "body": o.body}
            for o in rows]
