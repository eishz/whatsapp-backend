"""Tests F3+F4 Piloto 001 — implementado por Aladín. SQLite local."""
import json
import os
import sys
import unittest

sys.path.insert(0, ".")
os.environ["ADMIN_TOKEN"] = "token-de-teste"

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app import admin, catalog, orders, restaurant_flow
from app.models import Base, Order, OutboxMessage, Tenant, make_engine

T = "restaurante-apolo"
PHONE = "5545999990001"


class FlowAdmin(unittest.TestCase):
    def setUp(self):
        from sqlalchemy.pool import StaticPool
        from sqlalchemy import create_engine, event
        self.engine = create_engine("sqlite://", poolclass=StaticPool,
                                    connect_args={"check_same_thread": False})
        event.listen(self.engine, "connect",
                     lambda c, r: c.execute("PRAGMA foreign_keys=ON"))
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.s = self.factory()
        catalog.seed_restaurante_apolo(self.s)
        tenant = self.s.get(Tenant, T)
        tenant.config = json.dumps({"owner_phone": "5545999997777"})
        self.s.commit()

    def tearDown(self):
        self.s.close()

    def say(self, text, wamid=None):
        return restaurant_flow.handle(self.s, T, PHONE, text, wamid=wamid)

    def test_fluxo_completo_entrega(self):
        r = self.say("cardápio")
        self.assertIn("Prato feito com frango — R$ 22,00", r["answer"])
        self.say("1")            # frango
        r = self.say("2")        # 2x = 4400
        self.assertIn("Total: R$ 44,00", r["answer"])
        self.say("mais")
        self.say("5")            # refrigerante 600
        r = self.say("1")
        self.assertIn("Total: R$ 50,00", r["answer"])
        self.say("finalizar")
        self.say("Ztein")
        self.say("entrega")
        r = self.say("Rua das Flores, 123, Toledo")
        self.assertIn("Resumo do pedido (Ztein)", r["answer"])
        self.assertIn("Total: R$ 50,00", r["answer"])
        # Sin confirmación explícita no hay pedido ni notificación.
        self.assertEqual(self.s.scalars(select(Order)).all(), [])
        self.assertEqual(self.s.scalars(select(OutboxMessage)).all(), [])
        r = self.say("sim")
        self.assertEqual(r["status"], "ordered")
        self.assertEqual(r["total_cents"], 5000)
        order = self.s.get(Order, r["order_id"])
        self.assertEqual(order.status.value, "confirmed")
        self.assertEqual(order.fulfillment, "delivery")
        items = {i.product_name_snapshot: (i.quantity, i.unit_price_cents)
                 for i in order.items}
        self.assertEqual(items["Prato feito com frango"], (2, 2200))
        self.assertEqual(items["Refrigerante"], (1, 600))
        # Notificación propietario en outbox tras guardar.
        out = self.s.scalars(select(OutboxMessage)).all()
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].kind, "owner_new_order")
        self.assertEqual(out[0].recipient, "5545999997777")
        self.assertEqual(out[0].order_id, order.id)
        # Doble "sim" no duplica pedido.
        self.say("sim")
        self.assertEqual(len(self.s.scalars(select(Order)).all()), 1)
        # Status
        r = self.say("meu pedido")
        self.assertIn("confirmed", r["answer"])

    def test_preco_snapshot_e_mudanca_catalogo(self):
        self.say("cardápio"); self.say("6"); self.say("1")  # suco 700
        self.say("finalizar"); self.say("Ana"); self.say("retirada")
        # Precio cambia antes de confirmar: se cobra el vigente al confirmar.
        suco = [p for p in catalog.list_products(self.s, T) if p.sku == "suco"][0]
        catalog.update_product(self.s, T, suco.id, price_cents=800)
        self.s.commit()
        r = self.say("sim")
        self.assertEqual(r["total_cents"], 800)
        # Cambio posterior no altera el pedido guardado.
        catalog.update_product(self.s, T, suco.id, price_cents=900)
        self.s.commit()
        order = self.s.get(Order, r["order_id"])
        self.assertEqual(order.items[0].unit_price_cents, 800)

    def test_cancelar_e_humano_e_wamid_duplicado(self):
        r1 = self.say("cardápio", wamid="w1")
        r2 = self.say("cardápio", wamid="w1")
        self.assertEqual(r2["status"], "duplicate_ignored")
        self.say("2"); self.say("1"); self.say("finalizar")
        self.say("Beto"); self.say("retirada")
        r = self.say("não")
        self.assertEqual(r["status"], "cancelled")
        self.assertEqual(self.s.scalars(select(Order)).all(), [])
        r = self.say("humano")
        self.assertEqual(r["status"], "handoff")

    def test_estados_transicoes(self):
        self.say("cardápio"); self.say("3"); self.say("1")
        self.say("finalizar"); self.say("Cris"); self.say("retirada")
        oid = self.say("sim")["order_id"]
        with self.assertRaises(ValueError):
            orders.set_status(self.s, T, oid, "completed")  # salta estados
        for st in ("preparing", "ready", "completed"):
            orders.set_status(self.s, T, oid, st)
        with self.assertRaises(ValueError):
            orders.set_status(self.s, T, oid, "cancelled")

    def test_admin_auth_e_crud(self):
        self.say("cardápio"); self.say("1"); self.say("1")
        self.say("finalizar"); self.say("Ztein"); self.say("retirada")
        oid = self.say("sim")["order_id"]
        app = FastAPI()
        app.state.session_factory = self.factory
        app.include_router(admin.router)
        client = TestClient(app)
        base = f"/admin/{T}"
        self.assertEqual(client.get(f"{base}/orders").status_code, 401)
        self.assertEqual(client.get(f"{base}/orders",
                         headers={"X-Admin-Token": "errado"}).status_code, 401)
        h = {"X-Admin-Token": "token-de-teste"}
        rows = client.get(f"{base}/orders", headers=h).json()
        self.assertEqual(rows[0]["id"], oid)
        self.assertEqual(rows[0]["total_cents"], 2200)
        r = client.patch(f"{base}/orders/{oid}/status", headers=h,
                         json={"status": "preparing"})
        self.assertEqual(r.json()["status"], "preparing")
        self.assertEqual(client.patch(f"{base}/orders/{oid}/status", headers=h,
                         json={"status": "completed"}).status_code, 422)
        menu = client.get(f"{base}/menu", headers=h).json()
        self.assertEqual(len(menu), 6)
        pid = menu[0]["id"]
        r = client.patch(f"{base}/menu/{pid}", headers=h,
                         json={"price_cents": 2400})
        self.assertEqual(r.json()["price_cents"], 2400)
        self.assertEqual(client.get(f"{base}/customers", headers=h).json()[0]["name"],
                         "Ztein")
        self.assertTrue(client.get(f"{base}/conversations", headers=h).json())
        self.assertEqual(client.get(f"{base}/outbox", headers=h).json()[0]["kind"],
                         "owner_new_order")
        # Tenant ajeno no ve nada.
        self.assertEqual(client.get("/admin/otro/orders", headers=h).json(), [])


if __name__ == "__main__":
    unittest.main()
