import sys, unittest
sys.path.insert(0, ".")
from app.core import Store
from app import conversation as conv, panel

BARBER={"services":["Corte","Barba"],"slots":["2026-12-15 10:00","2026-12-15 11:00"],
        "products":["Cera"],"resource":"silla1","fallback":"humano"}
SHOP={"services":[],"slots":[],"products":["Camiseta","Pantalón"],"fallback":"humano"}

class Conv(unittest.TestCase):
    def setUp(self):
        self.s=Store(); self.s.add_tenant("b1","Barbería","barberia",BARBER)
        self.s.add_tenant("r1","Ropa","ropa",SHOP)
    def test_agenda_completa(self):
        self.assertEqual(conv.handle(self.s,"b1","c1","quiero agendar")["status"],"asking")
        conv.handle(self.s,"b1","c1","1"); conv.handle(self.s,"b1","c1","2")
        self.assertEqual(conv.handle(self.s,"b1","c1","sí")["status"],"booked")
    def test_sin_doble_reserva_ni_duplicado(self):
        for cust in ("c1","c2"):
            conv.handle(self.s,"b1",cust,"agendar"); conv.handle(self.s,"b1",cust,"1")
            conv.handle(self.s,"b1",cust,"1")
        self.assertEqual(conv.handle(self.s,"b1","c1","sí")["status"],"booked")
        self.assertEqual(conv.handle(self.s,"b1","c2","sí")["status"],"slot_taken")
    def test_pedido_y_cantidad_invalida(self):
        conv.handle(self.s,"r1","c9","pedido"); conv.handle(self.s,"r1","c9","1")
        self.assertEqual(conv.handle(self.s,"r1","c9","1000")["status"],"asking")
        conv.handle(self.s,"r1","c9","2")
        self.assertEqual(conv.handle(self.s,"r1","c9","sí")["status"],"ordered")
    def test_aislamiento_estado(self):
        conv.handle(self.s,"b1","c1","agendar")
        # mismo cliente en otro tenant no hereda el flujo
        self.assertEqual(conv.handle(self.s,"r1","c1","1")["status"],"no_flow")
    def test_humano_y_cancelar(self):
        conv.handle(self.s,"b1","c1","agendar")
        self.assertEqual(conv.handle(self.s,"b1","c1","humano")["status"],"handoff")

class Panel(unittest.TestCase):
    def setUp(self):
        self.s=Store(); self.s.add_tenant("b1","B","barberia",BARBER)
        self.s.add_tenant("r1","R","ropa",SHOP)
    def test_cola_aislada_claim_unico(self):
        h=panel.open_handoff(self.s,"b1","c1","duda")
        self.assertEqual(panel.open_handoff(self.s,"b1","c1")["status"],"already_open")
        self.assertEqual(len(panel.list_open(self.s,"r1")),0)
        self.assertEqual(panel.take(self.s,"b1",h["handoff_id"],"ana")["status"],"taken")
        self.assertEqual(panel.take(self.s,"b1",h["handoff_id"],"luis")["status"],"not_available")
        self.assertEqual(panel.close(self.s,"b1",h["handoff_id"],"luis")["status"],"not_owner_or_not_taken")
        self.assertEqual(panel.close(self.s,"b1",h["handoff_id"],"ana")["status"],"closed")

if __name__=="__main__": unittest.main()
