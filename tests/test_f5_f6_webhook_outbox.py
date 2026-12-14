"""Tests F5+F6 Piloto 001 — implementado por Aladín. SQLite, sin red,
sin credenciales reales: webhook simulado firmado con secreto de test,
envío con FakeTransport. Grupos: webhook, worker, B dos tenants,
C confirmación/cancelación repetida, D producto desactivado y cambio
de precio en carrito, E admin token y cruce de tenant."""
import hashlib
import hmac
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, ".")
os.environ["ADMIN_TOKEN"] = "token-de-teste"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import catalog, main as main_mod, orders, outbox_worker, restaurant_flow
from app.models import Base, Order, OutboxMessage, Product, Tenant
from app.sender import FakeTransport

T = "restaurante-apolo"
T2 = "restaurante-beta"
PHONE = "5545999990001"
OWNER = "5545999997777"
SECRET = "secreto-de-test-no-real"


def make_factory():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    event.listen(engine, "connect",
                 lambda c, r: c.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def seed_two_tenants(s):
    catalog.seed_restaurante_apolo(s)
    tenant = s.get(Tenant, T)
    tenant.config = json.dumps({"owner_phone": OWNER})
    s.add(Tenant(id=T2, name="Restaurante Beta", sector="restaurante",
                 config=json.dumps({"owner_phone": "5545999998888"})))
    s.flush()
    catalog.create_product(s, T2, "pizza", "Pizza Beta", 4000, sort_order=0)
    catalog.create_product(s, T2, "suco-beta", "Suco Beta", 900, sort_order=1)
    s.commit()


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.factory = make_factory()
        self.s = self.factory()
        seed_two_tenants(self.s)

    def tearDown(self):
        self.s.close()

    def say(self, text, tenant=T, phone=PHONE, wamid=None):
        return restaurant_flow.handle(self.s, tenant, phone, text,
                                      wamid=wamid)

    def order_flow(self, tenant=T, phone=PHONE):
        self.say("cardápio", tenant, phone)
        self.say("1", tenant, phone)
        self.say("1", tenant, phone)
        self.say("finalizar", tenant, phone)
        self.say("Ztein", tenant, phone)
        return self.say("retirada", tenant, phone)


class WebhookSimulado(BaseCase):
    def setUp(self):
        super().setUp()
        app = main_mod.create_app(
            session_factory=self.factory,
            tenant_by_phone={"111": T, "222": T2},
            app_secret=SECRET, verify_token="verify-de-test")
        self.client = TestClient(app)
        self.n = 0

    def post(self, text, phone_id="111", sender=PHONE, wamid=None,
             sign=True):
        self.n += 1
        payload = {"entry": [{"changes": [{"value": {
            "metadata": {"phone_number_id": phone_id},
            "messages": [{"id": wamid or f"wamid-{self.n}", "from": sender,
                          "type": "text", "text": {"body": text}}]}}]}]}
        body = json.dumps(payload).encode()
        sig = "sha256=" + hmac.new(SECRET.encode(), body,
                                   hashlib.sha256).hexdigest()
        headers = {"x-hub-signature-256": sig if sign else "sha256=" + "0" * 64,
                   "content-type": "application/json"}
        return self.client.post("/webhook", content=body, headers=headers)

    def outbox(self, kind=None):
        q = select(OutboxMessage).order_by(OutboxMessage.id)
        if kind:
            q = q.where(OutboxMessage.kind == kind)
        return list(self.s.scalars(q))

    def test_health_y_verify(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["db"], "ok")
        r = self.client.get("/webhook", params={
            "hub.mode": "subscribe", "hub.verify_token": "verify-de-test",
            "hub.challenge": "12345"})
        self.assertEqual(r.text, "12345")
        r = self.client.get("/webhook", params={
            "hub.mode": "subscribe", "hub.verify_token": "malo",
            "hub.challenge": "12345"})
        self.assertEqual(r.status_code, 403)

    def test_firma_invalida_403_sin_efecto(self):
        r = self.post("cardápio", sign=False)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.outbox(), [])

    def test_flujo_completo_por_webhook_y_worker(self):
        for text in ("cardápio", "1", "2", "finalizar", "Ztein",
                     "retirada"):
            r = self.post(text)
            self.assertEqual(r.status_code, 200)
        r = self.post("sim", wamid="wamid-confirm")
        self.assertEqual(r.json()["results"][0]["status"], "ordered")
        order = self.s.scalar(select(Order))
        self.assertIsNotNone(order)
        self.assertEqual(order.total_cents, 4400)
        # Respuestas cliente + aviso propietario encolados, nada enviado aún.
        replies = self.outbox("customer_reply")
        owner = self.outbox("owner_new_order")
        self.assertEqual(len(replies), 7)
        self.assertEqual(len(owner), 1)
        self.assertEqual(owner[0].recipient, OWNER)
        # Worker con transporte simulado: envía todo una sola vez.
        fake = FakeTransport()
        counts = outbox_worker.drain(self.s, lambda tid: fake)
        self.assertEqual(counts.get("sent"), 8)
        self.assertEqual(len(fake.sent), 8)
        counts = outbox_worker.drain(self.s, lambda tid: fake)
        self.assertEqual(counts.get("empty"), 1)
        self.assertEqual(len(fake.sent), 8)  # sin duplicados

    def test_wamid_duplicado_no_duplica_respuesta_ni_pedido(self):
        self.post("cardápio", wamid="dup-1")
        r = self.post("cardápio", wamid="dup-1")
        self.assertEqual(r.json()["results"][0]["status"],
                         "duplicate_ignored")
        self.assertEqual(len(self.outbox("customer_reply")), 1)


class WorkerOutbox(BaseCase):
    def enqueue(self, body="hola", tenant=T):
        m = OutboxMessage(tenant_id=tenant, recipient=PHONE, body=body,
                          kind="customer_reply")
        self.s.add(m); self.s.commit()
        return m

    def test_transitorio_reintenta_con_backoff_y_luego_envia(self):
        m = self.enqueue()
        fake = FakeTransport(["transient", "ok"])
        now = datetime.now(timezone.utc)
        r = outbox_worker.process_once(self.s, lambda t: fake, now=now,
                                       backoff_base_seconds=30)
        self.assertEqual(r["status"], "retry_scheduled")
        self.s.refresh(m)
        self.assertEqual((m.status, m.attempts), ("pending", 1))
        # Antes del backoff no se reintenta.
        r = outbox_worker.process_once(self.s, lambda t: fake, now=now)
        self.assertEqual(r["status"], "empty")
        r = outbox_worker.process_once(
            self.s, lambda t: fake, now=now + timedelta(seconds=31))
        self.assertEqual(r["status"], "sent")
        self.assertEqual(len(fake.sent), 1)

    def test_ambiguo_no_reenvia_y_permanente_falla(self):
        self.enqueue("a")
        self.enqueue("b")
        fake = FakeTransport(["ambiguous", "permanent"])
        r1 = outbox_worker.process_once(self.s, lambda t: fake)
        r2 = outbox_worker.process_once(self.s, lambda t: fake)
        self.assertEqual(r1["status"], "ambiguous_no_retry")
        self.assertEqual(r2["status"], "failed")
        self.assertEqual(fake.sent, [])
        r3 = outbox_worker.process_once(self.s, lambda t: fake)
        self.assertEqual(r3["status"], "empty")

    def test_sin_transporte_no_pierde_ni_gasta_intento(self):
        m = self.enqueue()
        r = outbox_worker.process_once(self.s, lambda t: None)
        self.assertEqual(r["status"], "no_transport")
        self.s.refresh(m)
        self.assertEqual((m.status, m.attempts), ("pending", 0))

    def test_claim_unico_dos_workers(self):
        self.enqueue()
        a = outbox_worker.claim_next(self.s, worker="w-a")
        b = outbox_worker.claim_next(self.s, worker="w-b")
        self.assertIsNotNone(a)
        self.assertIsNone(b)


class GrupoBDosTenants(BaseCase):
    def test_mismo_cliente_dos_restaurantes_aislados(self):
        r1 = self.say("cardápio", T)
        r2 = self.say("cardápio", T2)
        self.assertIn("Prato feito com frango", r1["answer"])
        self.assertIn("Pizza Beta", r2["answer"])
        self.assertNotIn("Pizza Beta", r1["answer"])
        # Pedido en cada tenant con el mismo teléfono.
        self.order_flow(T)
        self.assertEqual(self.say("sim", T)["status"], "ordered")
        self.order_flow(T2)
        self.assertEqual(self.say("sim", T2)["status"], "ordered")
        orders_t = list(self.s.scalars(select(Order).where(
            Order.tenant_id == T)))
        orders_t2 = list(self.s.scalars(select(Order).where(
            Order.tenant_id == T2)))
        self.assertEqual([o.total_cents for o in orders_t], [2200])
        self.assertEqual([o.total_cents for o in orders_t2], [4000])
        # Estado consultado por tenant no se cruza.
        self.assertIn("R$ 22,00", self.say("meu pedido", T)["answer"])
        self.assertIn("R$ 40,00", self.say("meu pedido", T2)["answer"])


class GrupoCConfirmacionCancelacion(BaseCase):
    def test_doble_sim_no_duplica_pedido(self):
        self.order_flow()
        r = self.say("sim", wamid="c-1")
        self.assertEqual(r["status"], "ordered")
        r = self.say("sim", wamid="c-1")  # mismo wamid
        self.assertEqual(r["status"], "duplicate_ignored")
        r = self.say("sim", wamid="c-2")  # sim nuevo tras confirmar
        self.assertNotEqual(r["status"], "ordered")
        self.assertEqual(len(list(self.s.scalars(select(Order)))), 1)
        self.assertEqual(len(list(self.s.scalars(select(OutboxMessage).where(
            OutboxMessage.kind == "owner_new_order")))), 1)

    def test_cancelar_repetido_y_en_confirmacion(self):
        self.order_flow()
        r = self.say("não")
        self.assertEqual(r["status"], "cancelled")
        r = self.say("cancelar")
        self.assertEqual(r["status"], "cancelled")
        self.assertEqual(list(self.s.scalars(select(Order))), [])
        # Cancelar a mitad de flujo también repetido sin error.
        self.say("cardápio"); self.say("1")
        self.assertEqual(self.say("cancelar")["status"], "cancelled")
        self.assertEqual(self.say("cancelar")["status"], "cancelled")
        self.assertEqual(list(self.s.scalars(select(Order))), [])


class GrupoDProductoPrecio(BaseCase):
    def test_producto_desactivado_en_carrito_bloquea_confirmacion(self):
        self.say("cardápio"); self.say("1"); self.say("1")
        p = catalog.list_products(self.s, T)[0]
        catalog.update_product(self.s, T, p.id, available=False)
        self.s.commit()
        # El menú ya no lo muestra.
        self.assertNotIn(p.name, self.say("cardápio", phone="5545999990002")["answer"])
        self.say("finalizar"); self.say("Ztein")
        r = self.say("retirada")  # resumen intenta total con desactivado
        self.assertIn(r["status"], ("error", "menu", "asking_confirm"))
        if r["status"] == "asking_confirm":
            r = self.say("sim")
            self.assertEqual(r["status"], "error")
        self.assertEqual(list(self.s.scalars(select(Order))), [])

    def test_cambio_precio_carrito_usa_precio_al_confirmar_y_snapshot(self):
        self.say("cardápio"); self.say("1"); self.say("1")  # frango 2200
        p = catalog.list_products(self.s, T)[0]
        catalog.update_product(self.s, T, p.id, price_cents=3000)
        self.s.commit()
        self.say("finalizar"); self.say("Ztein")
        r = self.say("retirada")
        # Resumen honesto con precio vigente al confirmar, no el viejo.
        self.assertIn("Total: R$ 30,00", r["answer"])
        r = self.say("sim")
        self.assertEqual(r["total_cents"], 3000)
        # Cambio posterior no altera el pedido guardado (snapshot).
        catalog.update_product(self.s, T, p.id, price_cents=9999)
        self.s.commit()
        order = self.s.scalar(select(Order))
        self.assertEqual(order.total_cents, 3000)
        self.assertEqual(order.items[0].unit_price_cents, 3000)


class GrupoEAdmin(BaseCase):
    def setUp(self):
        super().setUp()
        self.order_flow()
        self.say("sim")
        app = main_mod.create_app(session_factory=self.factory,
                                  tenant_by_phone={}, app_secret=SECRET,
                                  verify_token="x")
        self.client = TestClient(app)
        self.order = self.s.scalar(select(Order))

    def test_token_ausente_e_incorrecto_401(self):
        self.assertEqual(self.client.get(
            f"/admin/{T}/orders").status_code, 401)
        self.assertEqual(self.client.get(
            f"/admin/{T}/orders",
            headers={"X-Admin-Token": "malo"}).status_code, 401)

    def test_token_correcto_ok(self):
        r = self.client.get(f"/admin/{T}/orders",
                            headers={"X-Admin-Token": "token-de-teste"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 1)
        self.assertEqual(r.json()[0]["total_cents"], 2200)

    def test_cruce_tenant_404_y_sin_efecto(self):
        h = {"X-Admin-Token": "token-de-teste"}
        r = self.client.get(f"/admin/{T2}/orders/{self.order.id}",
                            headers=h)
        self.assertEqual(r.status_code, 404)
        r = self.client.patch(
            f"/admin/{T2}/orders/{self.order.id}/status",
            json={"status": "preparing"}, headers=h)
        self.assertEqual(r.status_code, 404)
        self.s.refresh(self.order)
        self.assertEqual(self.order.status.value, "confirmed")
        # Menú de otro tenant no expone ni modifica productos de Apolo.
        p = catalog.list_products(self.s, T)[0]
        r = self.client.patch(f"/admin/{T2}/menu/{p.id}",
                              json={"price_cents": 1}, headers=h)
        self.assertEqual(r.status_code, 404)
        self.s.refresh(p)
        self.assertEqual(p.price_cents, 2200)
        r = self.client.get(f"/admin/{T2}/orders", headers=h)
        self.assertEqual(r.json(), [])


if __name__ == "__main__":
    unittest.main()
