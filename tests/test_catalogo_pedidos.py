"""Tests F1+F2 Piloto 001 — implementado por Aladín. SQLite local, modelos Postgres-ready."""
import sys, unittest
sys.path.insert(0, ".")
from sqlalchemy.exc import IntegrityError
from app.models import Base, Customer, Order, OrderItem, OrderStatus, Tenant, make_engine
from app import catalog
from sqlalchemy.orm import sessionmaker


class CatalogoPedidos(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.s = sessionmaker(bind=self.engine, expire_on_commit=False)()
        catalog.seed_restaurante_apolo(self.s)

    def tearDown(self):
        self.s.close()

    def test_seed_apolo_precios_centavos(self):
        productos = {p.sku: p.price_cents for p in catalog.list_products(self.s, "restaurante-apolo")}
        self.assertEqual(productos, {
            "prato-feito-frango": 2200, "prato-feito-carne": 2500,
            "marmita-pequena": 1800, "marmita-grande": 2300,
            "refrigerante": 600, "suco": 700})
        self.assertEqual(catalog.format_brl(2200), "R$ 22,00")

    def test_seed_idempotente(self):
        catalog.seed_restaurante_apolo(self.s)
        self.assertEqual(len(catalog.list_products(self.s, "restaurante-apolo")), 6)
        self.assertEqual(len(catalog.list_categories(self.s, "restaurante-apolo")), 3)

    def test_crud_aislado_por_tenant(self):
        self.s.add(Tenant(id="otro", name="Otro", sector="restaurante")); self.s.commit()
        p = catalog.list_products(self.s, "restaurante-apolo")[0]
        self.assertIsNone(catalog.get_product(self.s, "otro", p.id))
        self.assertIsNone(catalog.update_product(self.s, "otro", p.id, price_cents=1))
        self.assertFalse(catalog.delete_product(self.s, "otro", p.id))
        self.assertEqual(catalog.list_products(self.s, "otro"), [])
        actualizado = catalog.update_product(self.s, "restaurante-apolo", p.id, price_cents=2300)
        self.assertEqual(actualizado.price_cents, 2300)

    def test_precio_invalido_rechazado(self):
        with self.assertRaises(ValueError):
            catalog.create_product(self.s, "restaurante-apolo", "x", "X", -100)
        with self.assertRaises(ValueError):
            catalog.create_product(self.s, "restaurante-apolo", "y", "Y", 19.99)

    def test_pedido_estados_y_total(self):
        cliente = Customer(tenant_id="restaurante-apolo", whatsapp_phone="5545999999999", name="Ztein")
        self.s.add(cliente); self.s.flush()
        orden = Order(tenant_id="restaurante-apolo", customer_id=cliente.id)
        self.s.add(orden); self.s.flush()
        self.assertEqual(orden.status, OrderStatus.draft)
        frango = [p for p in catalog.list_products(self.s, "restaurante-apolo")
                  if p.sku == "prato-feito-frango"][0]
        item = OrderItem(tenant_id="restaurante-apolo", order_id=orden.id,
                         product_id=frango.id, quantity=2,
                         unit_price_cents=frango.price_cents,
                         product_name_snapshot=frango.name)
        self.s.add(item); self.s.flush()
        orden.total_cents = item.subtotal_cents
        orden.status = OrderStatus.pending_confirmation
        self.s.commit()
        self.assertEqual(orden.total_cents, 4400)
        self.assertEqual({s.value for s in OrderStatus},
                         {"draft", "pending_confirmation", "confirmed", "preparing",
                          "ready", "completed", "cancelled"})

    def test_order_item_no_cruza_tenant(self):
        self.s.add(Tenant(id="otro", name="Otro", sector="restaurante"))
        cliente = Customer(tenant_id="restaurante-apolo", whatsapp_phone="5545111111111")
        self.s.add(cliente); self.s.flush()
        orden = Order(tenant_id="restaurante-apolo", customer_id=cliente.id)
        self.s.add(orden); self.s.flush()
        ajeno = catalog.create_product(self.s, "otro", "ajeno", "Ajeno", 1000)
        self.s.add(OrderItem(tenant_id="restaurante-apolo", order_id=orden.id,
                             product_id=ajeno.id, quantity=1, unit_price_cents=1000))
        with self.assertRaises(IntegrityError):
            self.s.commit()
        self.s.rollback()


if __name__ == "__main__":
    unittest.main()
