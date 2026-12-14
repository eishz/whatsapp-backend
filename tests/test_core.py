import hashlib, hmac, sys, unittest
sys.path.insert(0, "app")
from core import Store, process_message, verify_signature

BARBER = {"faq": [{"keywords": ["horario"], "answer": "Abrimos 9 a 19."}],
          "booking_answer": "¿Corte o barba? ¿Qué día?", "fallback": "Te atiende una persona."}
CLINIC = {"faq": [{"keywords": ["horario"], "answer": "Atendemos 8 a 18."}],
          "booking_answer": "¿Qué especialidad y qué día?", "fallback": "Te atiende una persona."}

class Fase1(unittest.TestCase):
    def setUp(self):
        self.s = Store(); self.s.add_tenant("b1", "Barbería", "barberia", BARBER)
        self.s.add_tenant("c1", "Clínica", "medico", CLINIC)
    def test_firma_valida_e_invalida(self):
        body = b'{"x":1}'
        sig = "sha256=" + hmac.new(b"secreto", body, hashlib.sha256).hexdigest()
        self.assertTrue(verify_signature(body, sig, "secreto"))
        self.assertFalse(verify_signature(body, sig, "otro"))
        self.assertFalse(verify_signature(body, "", "secreto"))
    def test_idempotencia(self):
        a = process_message(self.s, "b1", "w1", "5511", "¿horario?")
        b = process_message(self.s, "b1", "w1", "5511", "¿horario?")
        self.assertEqual(a["status"], "queued"); self.assertEqual(b["status"], "duplicate_ignored")
        self.assertEqual(len(self.s.pending_outbox("b1")), 1)
    def test_aislamiento_tenant(self):
        process_message(self.s, "b1", "w1", "5511", "¿horario?")
        process_message(self.s, "c1", "w1", "5522", "¿horario?")
        self.assertIn("9 a 19", self.s.pending_outbox("b1")[0][1])
        self.assertIn("8 a 18", self.s.pending_outbox("c1")[0][1])
    def test_tenant_desconocido_y_cita(self):
        self.assertEqual(process_message(self.s, "x", "w9", "1", "hola")["status"],
                         "rejected_unknown_tenant")
        r = process_message(self.s, "c1", "w2", "5522", "quiero agendar una cita")
        self.assertIn("especialidad", r["answer"])

if __name__ == "__main__":
    unittest.main()

class Extra(unittest.TestCase):
    def test_firma_cuerpo_modificado_y_ausente(self):
        body=b'{"x":1}'; sig="sha256="+hmac.new(b"s",body,hashlib.sha256).hexdigest()
        self.assertFalse(verify_signature(b'{"x":2}',sig,"s"))
        self.assertFalse(verify_signature(body,"","s"))
    def test_outbox_claim_unico(self):
        s=Store(); s.add_tenant("b1","B","barberia",BARBER)
        process_message(s,"b1","w1","5511","horario")
        self.assertIsNotNone(s.claim_outbox("b1"))
        self.assertIsNone(s.claim_outbox("b1"))

class Extra2(unittest.TestCase):
    def test_firma_malformada(self):
        self.assertFalse(verify_signature(b"x","sha256=abc","s"))
    def test_cancelar_no_crea_cita(self):
        s=Store(); s.add_tenant("b1","B","barberia",BARBER)
        r=process_message(s,"b1","w1","5511","quiero cancelar mi cita")
        self.assertIn("cancelar",r["answer"])

class Extra3(unittest.TestCase):
    def test_recuperacion_bloqueo_vencido(self):
        s=Store(); s.add_tenant("b1","B","barberia",BARBER)
        process_message(s,"b1","w1","5511","horario")
        self.assertIsNotNone(s.claim_outbox("b1","w-a"))
        s.db.execute("UPDATE outbox SET locked_until=datetime('now','-1 minute')"); s.db.commit()
        self.assertIsNotNone(s.claim_outbox("b1","w-b"))
