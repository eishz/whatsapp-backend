"""Envío WhatsApp Cloud API simulable. Sin credenciales reales en código.

Transporte inyectable: en producción un adaptador HTTPS lee token y
phone_number_id de variables de entorno; en pruebas, un fake.
Resultado ambiguo (Meta pudo aceptar y se cortó la conexión) NO se
reenvía a ciegas: queda 'ambiguous' para revisión, evitando duplicados.
"""
import json, urllib.request

class TransientError(Exception): pass
class PermanentError(Exception): pass
class AmbiguousError(Exception): pass

class FakeTransport:
    """Simulador para pruebas locales. outcomes: lista de ok/transient/permanent/ambiguous."""
    def __init__(self, outcomes=None):
        self.outcomes = list(outcomes or ["ok"]); self.sent = []
    def send_text(self, recipient, body):
        outcome = self.outcomes.pop(0) if self.outcomes else "ok"
        if outcome == "transient": raise TransientError("fallo temporal simulado")
        if outcome == "permanent": raise PermanentError("error permanente simulado")
        if outcome == "ambiguous": raise AmbiguousError("resultado ambiguo simulado")
        self.sent.append((recipient, body))
        return {"messages": [{"id": f"sim-{len(self.sent)}"}]}

class CloudApiTransport:
    """Adaptador real; token solo por entorno, nunca en código ni logs."""
    def __init__(self, access_token, phone_number_id, timeout=15):
        # Seguro por defecto (Aladín): el id va en la URL, solo dígitos.
        if not access_token or not str(phone_number_id).isdigit():
            raise ValueError("faltan credenciales de entorno o phone_number_id inválido")
        self._token, self._phone, self._timeout = access_token, phone_number_id, timeout
    def send_text(self, recipient, body):
        payload = json.dumps({"messaging_product": "whatsapp", "to": recipient,
                              "type": "text", "text": {"body": body}}).encode()
        req = urllib.request.Request(
            f"https://graph.facebook.com/v21.0/{self._phone}/messages", data=payload,
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})
        try:
            # Host fijo https de Meta e id solo dígitos (validado arriba): B310 no aplica.
            with urllib.request.urlopen(req, timeout=self._timeout) as r:  # nosec B310
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise (TransientError if e.code >= 500 else PermanentError)(f"HTTP {e.code}")
        except Exception:
            raise AmbiguousError("conexión cortada tras enviar")

def _ensure(store):
    cols = [r[1] for r in store.db.execute("PRAGMA table_info(outbox)")]
    if "provider_id" not in cols:
        store.db.execute("ALTER TABLE outbox ADD COLUMN provider_id TEXT"); store.db.commit()

def process_outbox_once(store, tenant_id, transport, worker="worker-1"):
    """Reclama y envía un trabajo. Devuelve estado; nunca duplica a ciegas."""
    _ensure(store)
    job = store.claim_outbox(tenant_id, worker)
    if job is None: return {"status": "empty"}
    job_id, recipient, body = job
    try:
        result = transport.send_text(recipient, body)
        provider_id = result.get("messages", [{}])[0].get("id", "")
        store.db.execute("UPDATE outbox SET status='sent',provider_id=?,locked_until=NULL,worker_id=NULL WHERE id=? AND worker_id=?",
                         (provider_id, job_id, worker)); store.db.commit()
        return {"status": "sent", "provider_id": provider_id}
    except AmbiguousError:
        store.db.execute("UPDATE outbox SET status='ambiguous',last_error='ambiguous',locked_until=NULL,worker_id=NULL WHERE id=? AND worker_id=?",
                         (job_id, worker)); store.db.commit()
        return {"status": "ambiguous_no_retry"}
    except PermanentError:
        store.db.execute("UPDATE outbox SET status='failed',last_error='permanent',locked_until=NULL,worker_id=NULL WHERE id=? AND worker_id=?",
                         (job_id, worker)); store.db.commit()
        return {"status": "failed"}
    except TransientError:
        row = store.db.execute("SELECT attempts FROM outbox WHERE id=?", (job_id,)).fetchone()
        status = "failed" if row and row[0] >= 5 else "pending"
        store.db.execute("UPDATE outbox SET status=?,last_error='transient',locked_until=NULL,worker_id=NULL WHERE id=? AND worker_id=?",
                         (status, job_id, worker)); store.db.commit()
        return {"status": "retry_scheduled" if status == "pending" else "failed"}
