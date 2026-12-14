"""FastAPI Piloto 001 — implementado por Aladín (F5).

Webhook Meta conectado al flujo restaurante persistente: firma
HMAC-SHA256 sobre el cuerpo original, tenant resuelto solo en servidor
(phone_number_id -> tenant_id por entorno), idempotencia por wamid en
el flujo, respuesta al cliente encolada en outbox_messages para que el
worker la envíe con reintentos sin duplicar. Secretos solo por entorno.
Tenant sin registro en BD cae al núcleo FAQ anterior (compatibilidad).
"""
import os

from fastapi import FastAPI, Request, Response
from sqlalchemy import text

from . import restaurant_flow
from .admin import router as admin_router
from .core import Store, process_message, verify_signature
from .models import Base, OutboxMessage, Tenant, make_engine, make_session_factory


def _tenant_by_phone(env_value):
    return dict(p.split(":", 1) for p in (env_value or "").split(",")
                if ":" in p)


def create_app(session_factory=None, tenant_by_phone=None, app_secret=None,
               verify_token=None, legacy_store=None):
    app = FastAPI(title="Apolo WhatsApp Agent — Piloto 001")
    db_url = os.environ.get("DATABASE_URL", "sqlite:///apolo-piloto.db")
    app.state.session_factory = session_factory or make_session_factory(db_url)
    if session_factory is None and os.environ.get("CREATE_TABLES") == "1":
        Base.metadata.create_all(make_engine(db_url))  # dev; prod: Alembic
    app.state.tenant_by_phone = (
        tenant_by_phone if tenant_by_phone is not None
        else _tenant_by_phone(os.environ.get("TENANT_BY_PHONE", "")))
    app.state.app_secret = (app_secret if app_secret is not None
                            else os.environ.get("WHATSAPP_APP_SECRET", ""))
    app.state.verify_token = (verify_token if verify_token is not None
                              else os.environ.get("WHATSAPP_VERIFY_TOKEN", ""))
    app.state.legacy_store = legacy_store or Store(
        os.environ.get("DATABASE_PATH", "apolo.db"))
    app.include_router(admin_router)

    @app.get("/health")
    async def health(request: Request):
        session = request.app.state.session_factory()
        try:
            session.execute(text("SELECT 1"))
        except Exception:
            return Response(content='{"status":"degraded","db":"error"}',
                            status_code=503, media_type="application/json")
        finally:
            session.close()
        return {"status": "ok", "db": "ok"}

    @app.get("/webhook")
    async def verify(request: Request):
        q = request.query_params
        token = request.app.state.verify_token
        if (q.get("hub.mode") == "subscribe" and token
                and q.get("hub.verify_token") == token):
            return Response(content=q.get("hub.challenge", ""),
                            media_type="text/plain")
        return Response(content="Error de verificación", status_code=403)

    @app.post("/webhook")
    async def receive(request: Request):
        body = await request.body()
        if not verify_signature(body, request.headers.get(
                "x-hub-signature-256", ""), request.app.state.app_secret):
            return Response(content="Firma inválida", status_code=403)
        try:
            data = await request.json()
        except Exception:
            return Response(content="JSON inválido", status_code=400)
        results = []
        for entry in data.get("entry", []) or []:
            for change in entry.get("changes", []) or []:
                value = change.get("value", {}) or {}
                phone_id = (value.get("metadata", {}) or {}).get(
                    "phone_number_id", "")
                tenant_id = request.app.state.tenant_by_phone.get(phone_id)
                for msg in value.get("messages", []) or []:
                    results.append(_handle_message(request, tenant_id, msg))
        return {"status": "success", "results": results}

    return app


def _handle_message(request, tenant_id, msg):
    if not tenant_id or not isinstance(msg, dict) or msg.get("type") != "text":
        return {"status": "ignored"}
    wamid = msg.get("id", "")
    sender = msg.get("from", "")
    text_body = (msg.get("text", {}) or {}).get("body", "")
    if not wamid or not sender or not text_body:
        return {"status": "ignored_malformed"}
    session = request.app.state.session_factory()
    try:
        if session.get(Tenant, tenant_id) is None:
            # Compatibilidad: tenant no migrado al modelo nuevo.
            r = process_message(request.app.state.legacy_store, tenant_id,
                                wamid, sender, text_body)
            return {"status": r.get("status", "queued"), "legacy": True}
        r = restaurant_flow.handle(session, tenant_id, sender, text_body,
                                   wamid=wamid)
        # Respuesta al cliente vía outbox: el worker envía sin duplicar.
        # Duplicado (wamid repetido) no encola segunda respuesta.
        if r.get("answer") and r.get("status") != "duplicate_ignored":
            session.add(OutboxMessage(
                tenant_id=tenant_id, recipient=sender, body=r["answer"],
                kind="customer_reply",
                order_id=r.get("order_id")))
            session.commit()
        return {"status": r.get("status", "ok"),
                **({"order_id": r["order_id"]} if r.get("order_id") else {})}
    finally:
        session.close()


app = create_app()
