"""Flujo conversacional pt-BR Restaurante Apolo — implementado por Aladín (F3).

Determinista, sin IA: precios siempre del catálogo persistente.
Pasos: menu -> qty -> (mais/finalizar) -> nome -> entrega/retirada ->
endereço (se entrega) -> resumo -> confirmação explícita -> pedido.
Comandos: cardápio/menu, cancelar, humano/atendente, meu pedido.
"""
import json
import unicodedata

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import catalog, orders
from .models import ConversationState, HandoffRecord, MessageLog, Tenant

YES = {"sim", "s", "confirmo", "ok", "confirmar"}
NO = {"nao", "n", "cancelar"}


def _norm(t):
    t = unicodedata.normalize("NFKD", (t or "").strip().lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _state(session, tenant_id, phone):
    st = session.get(ConversationState, (tenant_id, phone))
    if st is None:
        st = ConversationState(tenant_id=tenant_id, customer_phone=phone,
                               step="menu", data="{}")
        session.add(st); session.flush()
    return st


def _save(session, st, step, data):
    st.step, st.data = step, json.dumps(data)
    session.commit()


def _menu_text(session, tenant_id, tenant_name):
    products = catalog.list_products(session, tenant_id, only_available=True)
    lines = [f"Olá! Bem-vindo ao {tenant_name}. Cardápio de hoje:"]
    for i, p in enumerate(products, 1):
        lines.append(f"{i}. {p.name} — {catalog.format_brl(p.price_cents)}")
    lines.append("Responda com o número do item para adicionar ao pedido.")
    return "\n".join(lines), products


def _cart_text(session, tenant_id, cart):
    total, lines = orders.cart_total_cents(session, tenant_id, cart)
    txt = "\n".join(f"{q}x {p.name} — {catalog.format_brl(s)}" for p, q, s in lines)
    return f"{txt}\nTotal: {catalog.format_brl(total)}", total


def handle(session, tenant_id, phone, text, wamid=None):
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        return {"status": "rejected_unknown_tenant", "answer": ""}
    # Idempotencia por wamid: duplicado no reprocesa.
    if wamid:
        exists = session.scalar(select(MessageLog).where(
            MessageLog.tenant_id == tenant_id, MessageLog.wamid == wamid))
        if exists:
            return {"status": "duplicate_ignored", "answer": ""}
    session.add(MessageLog(tenant_id=tenant_id, customer_phone=phone,
                           direction="in", body=text, wamid=wamid))
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return {"status": "duplicate_ignored", "answer": ""}

    st = _state(session, tenant_id, phone)
    data = json.loads(st.data or "{}")
    cart = data.get("cart", [])
    t = _norm(text)

    def reply(status, answer, **extra):
        session.add(MessageLog(tenant_id=tenant_id, customer_phone=phone,
                               direction="out", body=answer))
        session.commit()
        return {"status": status, "answer": answer, **extra}

    if t in ("humano", "atendente", "pessoa"):
        session.add(HandoffRecord(tenant_id=tenant_id, customer_phone=phone,
                                  reason="cliente pediu humano"))
        _save(session, st, "menu", {})
        return reply("handoff", "Certo! Vou chamar um atendente humano. "
                                "Aguarde um momento, por favor.")
    if t == "cancelar" and st.step != "confirm":
        _save(session, st, "menu", {})
        return reply("cancelled", "Pedido cancelado. Quando quiser, "
                                  "responda 'cardápio' para recomeçar.")
    if t in ("meu pedido", "status", "acompanhar"):
        order = orders.last_order(session, tenant_id, phone)
        if order is None:
            return reply("no_order", "Você ainda não tem pedidos aqui.")
        return reply("order_status",
                     f"Pedido #{order.id}: {order.status.value}. "
                     f"Total {catalog.format_brl(order.total_cents)}.",
                     order_id=order.id)

    if st.step == "menu" or t in ("cardapio", "menu", "ola", "oi", "bom dia"):
        if t in ("cardapio", "menu", "ola", "oi", "bom dia") or not t.isdigit():
            menu, _ = _menu_text(session, tenant_id, tenant.name)
            _save(session, st, "menu", data)
            return reply("menu", menu)
        # número en paso menu = elegir producto
        products = catalog.list_products(session, tenant_id, only_available=True)
        idx = int(t) - 1
        if not 0 <= idx < len(products):
            menu, _ = _menu_text(session, tenant_id, tenant.name)
            return reply("menu", "Item não encontrado.\n" + menu)
        p = products[idx]
        data["pending_product_id"] = p.id
        _save(session, st, "qty", data)
        return reply("asking_qty",
                     f"{p.name} ({catalog.format_brl(p.price_cents)}). "
                     "Quantas unidades? (1-99)")

    if st.step == "qty":
        if not t.isdigit() or not 1 <= int(t) <= 99:
            return reply("asking_qty", "Diga uma quantidade entre 1 e 99.")
        pid = data.pop("pending_product_id", None)
        if pid is None:
            _save(session, st, "menu", {})
            menu, _ = _menu_text(session, tenant_id, tenant.name)
            return reply("menu", menu)
        for item in cart:
            if item["product_id"] == pid:
                item["quantity"] += int(t)
                break
        else:
            cart.append({"product_id": pid, "quantity": int(t)})
        data["cart"] = cart
        _save(session, st, "more", data)
        cart_txt, _ = _cart_text(session, tenant_id, cart)
        return reply("cart", f"Adicionado!\n{cart_txt}\n"
                             "Responda 'mais' para adicionar outro item "
                             "ou 'finalizar' para concluir.")

    if st.step == "more":
        if t == "mais":
            menu, _ = _menu_text(session, tenant_id, tenant.name)
            _save(session, st, "menu", data)
            return reply("menu", menu)
        if t == "finalizar":
            if not cart:
                menu, _ = _menu_text(session, tenant_id, tenant.name)
                _save(session, st, "menu", {})
                return reply("menu", menu)
            _save(session, st, "name", data)
            return reply("asking_name", "Qual é o seu nome?")
        return reply("cart", "Responda 'mais' ou 'finalizar'.")

    if st.step == "name":
        name = text.strip()
        if len(name) < 2:
            return reply("asking_name", "Qual é o seu nome?")
        data["name"] = name
        _save(session, st, "fulfillment", data)
        return reply("asking_fulfillment",
                     "Será entrega ou retirada no local? "
                     "Responda 'entrega' ou 'retirada'.")

    if st.step == "fulfillment":
        if t in ("entrega", "delivery"):
            data["fulfillment"] = "delivery"
            _save(session, st, "address", data)
            return reply("asking_address", "Qual é o endereço de entrega?")
        if t in ("retirada", "retirar", "pickup"):
            data["fulfillment"] = "pickup"
            return _summary(session, st, data, tenant_id, reply)
        return reply("asking_fulfillment",
                     "Responda 'entrega' ou 'retirada', por favor.")

    if st.step == "address":
        if len(text.strip()) < 5:
            return reply("asking_address", "Qual é o endereço completo de entrega?")
        data["address"] = text.strip()
        return _summary(session, st, data, tenant_id, reply)

    if st.step == "confirm":
        if t in NO:
            _save(session, st, "menu", {})
            return reply("cancelled", "Sem problema, pedido não confirmado. "
                                      "Responda 'cardápio' quando quiser.")
        if t not in YES:
            return reply("asking_confirm",
                         "Responda 'sim' para confirmar ou 'não' para cancelar.")
        try:
            order = orders.confirm_order(
                session, tenant_id, phone, cart, data.get("name", ""),
                data.get("fulfillment", "pickup"), data.get("address", ""))
        except ValueError as e:
            _save(session, st, "menu", {})
            return reply("error", f"Não consegui confirmar: {e}. "
                                  "Responda 'cardápio' para recomeçar.")
        _save(session, st, "menu", {})
        return reply("ordered",
                     f"✅ Pedido #{order.id} confirmado! "
                     f"Total {catalog.format_brl(order.total_cents)}. "
                     "Obrigado pela preferência!",
                     order_id=order.id, total_cents=order.total_cents)

    _save(session, st, "menu", {})
    menu, _ = _menu_text(session, tenant_id, tenant.name)
    return reply("menu", menu)


def _summary(session, st, data, tenant_id, reply):
    try:
        cart_txt, _ = _cart_text(session, tenant_id, data.get("cart", []))
    except ValueError as e:
        # F5: producto desactivado/cambiado en carrito: error honesto,
        # sin pedido y sin resumen con precio inventado.
        _save(session, st, "menu", {})
        return reply("error", f"Não consegui concluir: {e}. "
                              "Responda 'cardápio' para recomeçar.")
    _save(session, st, "confirm", data)
    entrega = (f"Entrega: {data.get('address','')}"
               if data.get("fulfillment") == "delivery" else "Retirada no local")
    return reply("asking_confirm",
                 f"Resumo do pedido ({data.get('name','')}):\n{cart_txt}\n"
                 f"{entrega}\nConfirma? Responda 'sim' ou 'não'.")
