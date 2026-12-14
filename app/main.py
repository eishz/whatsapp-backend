"""FastAPI fase 1. Secretos solo por variables de entorno."""
import os
from fastapi import FastAPI, Request, Response
from .core import Store, process_message, verify_signature

app = FastAPI(title="Apolo WhatsApp Agent — Fase 1")
store = Store(os.environ.get("DATABASE_PATH", "apolo.db"))
VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
# phone_number_id -> tenant_id, ej. "123:barberia1,456:clinica1"
TENANT_BY_PHONE = dict(
    p.split(":", 1) for p in os.environ.get("TENANT_BY_PHONE", "").split(",") if ":" in p)

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/webhook")
async def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and VERIFY_TOKEN and q.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(content=q.get("hub.challenge", ""), media_type="text/plain")
    return Response(content="Error de verificación", status_code=403)

@app.post("/webhook")
async def receive(request: Request):
    body = await request.body()
    if not verify_signature(body, request.headers.get("x-hub-signature-256", ""), APP_SECRET):
        return Response(content="Firma inválida", status_code=403)
    data = await request.json()
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            tenant_id = TENANT_BY_PHONE.get(value.get("metadata", {}).get("phone_number_id", ""))
            for msg in value.get("messages", []):
                if tenant_id and msg.get("type") == "text":
                    process_message(store, tenant_id, msg["id"], msg["from"], msg["text"]["body"])
    return {"status": "success"}
