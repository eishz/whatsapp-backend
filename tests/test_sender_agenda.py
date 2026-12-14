import sys, unittest
sys.path.insert(0, "app")
from core import Store, process_message
from sender import FakeTransport, process_outbox_once
from agenda import book, cancel, list_appointments

CFG = {"faq": [{"keywords": ["horario"], "answer": "9 a 19"}], "fallback": "humano"}

class Sender(unittest.TestCase):
    def setUp(self):
        self.s = Store(); self.s.add_tenant("b1", "B", "barberia", CFG)
        self.s.add_tenant("c1", "C", "medico", CFG)
        process_message(self.s, "b1", "w1", "5511", "horario")
    def test_envio_ok_una_sola_vez(self):
        t = FakeTransport()
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "sent")
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "empty")
        self.assertEqual(len(t.sent), 1)
    def test_transitorio_reintenta_sin_duplicar(self):
        t = FakeTransport(["transient", "ok"])
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "retry_scheduled")
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "sent")
        self.assertEqual(len(t.sent), 1)
    def test_ambiguo_no_reenvia_a_ciegas(self):
        t = FakeTransport(["ambiguous", "ok"])
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "ambiguous_no_retry")
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "empty")
    def test_permanente_falla_y_aislamiento(self):
        t = FakeTransport(["permanent"])
        self.assertEqual(process_outbox_once(self.s, "c1", t)["status"], "empty")  # otro tenant no ve el trabajo
        self.assertEqual(process_outbox_once(self.s, "b1", t)["status"], "failed")

class Agenda(unittest.TestCase):
    def setUp(self):
        self.s = Store(); self.s.add_tenant("b1", "B", "barberia", CFG)
        self.s.add_tenant("r1", "R", "restaurante", CFG)
    def test_sin_doble_reserva(self):
        a = book(self.s, "b1", "silla1", "5511", "2026-12-15T10:00", "corte")
        b = book(self.s, "b1", "silla1", "5522", "2026-12-15T10:00", "barba")
        self.assertEqual(a["status"], "confirmed"); self.assertEqual(b["status"], "slot_taken")
    def test_repeticion_idempotente(self):
        a = book(self.s, "b1", "silla1", "5511", "2026-12-15T10:00", "corte")
        b = book(self.s, "b1", "silla1", "5511", "2026-12-15T10:00", "corte")
        self.assertEqual(b["status"], "duplicate_ignored")
        self.assertEqual(a["appointment_id"], b["appointment_id"])
    def test_mismo_horario_otro_tenant_ok(self):
        book(self.s, "b1", "silla1", "5511", "2026-12-15T10:00")
        r = book(self.s, "r1", "silla1", "5533", "2026-12-15T10:00")
        self.assertEqual(r["status"], "confirmed")
        self.assertEqual(len(list_appointments(self.s, "b1")), 1)
    def test_cancelar_libera_y_solo_dueno(self):
        a = book(self.s, "b1", "silla1", "5511", "2026-12-15T10:00")
        self.assertEqual(cancel(self.s, "b1", a["appointment_id"], "9999")["status"],
                         "not_found_or_not_owner")
        self.assertEqual(cancel(self.s, "b1", a["appointment_id"], "5511")["status"], "cancelled")
        b = book(self.s, "b1", "silla1", "5522", "2026-12-15T10:00")
        self.assertEqual(b["status"], "confirmed")
    def test_tenant_desconocido(self):
        self.assertEqual(book(self.s, "x", "silla1", "1", "2026-12-15T10:00")["status"],
                         "rejected_unknown_tenant")

if __name__ == "__main__":
    unittest.main()
