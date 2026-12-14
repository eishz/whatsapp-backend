"""Pedidos transaccionales Piloto 001 — implementado por Aladín (F3/F4).

Precio copia (snapshot) al confirmar, leído del catálogo persistente en
ese momento; nunca inventado. Notificación al propietario solo en la
misma transacción que guarda el pedido confirmado (outbox), nunca antes.
"""
import json

from sqlalchemy import select

from .catalog import format_brl, get_product
from .models import Customer, Order, OrderItem, OrderStatus, OutboxMessage, Tenant

TRANSITIONS = {
    OrderStatus.draft: {OrderStatus.pending_confirmation, OrderStatus.cancelled},
    OrderStatus.pending_confirmation: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.preparing, OrderStatus.cancelled},
    OrderStatus.preparing: {OrderStatus.ready, OrderStatus.cancelled},
    OrderStatus.ready: {OrderStatus.completed},
    OrderStatus.completed: set(),
    OrderStatus.cancelled: set(),
}


def get_or_create_customer(session, tenant_id, phone, name=""):
    c = session.scalar(select(Customer).where(
        Customer.tenant_id == tenant_id, Customer.whatsapp_phone == phone))
    if c is None:
        c = Customer(tenant_id=tenant_id, whatsapp_phone=phone, name=name)
        session.add(c); session.flush()
    elif name and not c.name:
        c.name = name
    return c


def cart_total_cents(session, tenant_id, cart):
    """cart: [{product_id, quantity}] -> (total, líneas con precio actual)."""
    total, lines = 0, []
    for item in cart:
        p = get_product(session, tenant_id, item["product_id"])
        if p is None or not p.available:
            raise ValueError("produto indisponível")
        qty = int(item["quantity"])
        if not 1 <= qty <= 99:
            raise ValueError("quantidade inválida")
        lines.append((p, qty, p.price_cents * qty))
        total += p.price_cents * qty
    return total, lines


def confirm_order(session, tenant_id, phone, cart, name, fulfillment, address=""):
    """Crea pedido confirmado + items snapshot + outbox propietario, atómico."""
    if fulfillment not in ("delivery", "pickup"):
        raise ValueError("modalidade inválida")
    if fulfillment == "delivery" and not address.strip():
        raise ValueError("endereço obrigatório para entrega")
    if not cart:
        raise ValueError("carrinho vazio")
    total, lines = cart_total_cents(session, tenant_id, cart)
    customer = get_or_create_customer(session, tenant_id, phone, name)
    order = Order(tenant_id=tenant_id, customer_id=customer.id,
                  status=OrderStatus.confirmed, fulfillment=fulfillment,
                  address=address.strip(), total_cents=total)
    session.add(order); session.flush()
    for p, qty, _sub in lines:
        session.add(OrderItem(tenant_id=tenant_id, order_id=order.id,
                              product_id=p.id, quantity=qty,
                              unit_price_cents=p.price_cents,
                              product_name_snapshot=p.name))
    session.flush()
    # Notificación propietario: solo tras guardar el pedido (misma tx).
    tenant = session.get(Tenant, tenant_id)
    owner = ""
    try:
        owner = json.loads(tenant.config or "{}").get("owner_phone", "") if tenant else ""
    except Exception:
        owner = ""
    if owner:
        resumo = "\n".join(f"{q}x {p.name} — {format_brl(s)}" for p, q, s in lines)
        session.add(OutboxMessage(
            tenant_id=tenant_id, recipient=owner, kind="owner_new_order",
            order_id=order.id,
            body=(f"Novo pedido #{order.id} ({name or phone})\n{resumo}\n"
                  f"Total: {format_brl(total)}\n"
                  f"{'Entrega: ' + address if fulfillment == 'delivery' else 'Retirada no local'}")))
    session.commit()
    return order


def set_status(session, tenant_id, order_id, new_status):
    order = session.scalar(select(Order).where(
        Order.tenant_id == tenant_id, Order.id == order_id))
    if order is None:
        return None
    if isinstance(new_status, str):
        new_status = OrderStatus(new_status)
    if new_status not in TRANSITIONS[order.status]:
        raise ValueError(f"transição inválida: {order.status.value} -> {new_status.value}")
    order.status = new_status
    session.commit()
    return order


def last_order(session, tenant_id, phone):
    return session.scalar(
        select(Order).join(Customer, (Customer.tenant_id == Order.tenant_id)
                           & (Customer.id == Order.customer_id))
        .where(Order.tenant_id == tenant_id, Customer.whatsapp_phone == phone)
        .order_by(Order.id.desc()))
