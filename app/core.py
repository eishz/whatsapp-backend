"""Núcleo fase 1: firma, idempotencia, tenant, FAQ y outbox. Solo stdlib."""
import hashlib, hmac, json, re, sqlite3, unicodedata

def verify_signature(body: bytes, header: str, app_secret: str) -> bool:
    if not app_secret or not header or not re.fullmatch(r"sha256=[0-9a-f]{64}", header):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))

def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))

class Store:
    """SQLite local/pruebas. En producción: PostgreSQL con el mismo modelo."""
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS tenants(id TEXT PRIMARY KEY, name TEXT, sector TEXT, config TEXT);
        CREATE TABLE IF NOT EXISTS inbound(tenant_id TEXT, wamid TEXT, sender TEXT, body TEXT,
            PRIMARY KEY(tenant_id, wamid));
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT,
            recipient TEXT, body TEXT, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0, locked_until TEXT, last_error TEXT, worker_id TEXT);
        """)
    def add_tenant(self, tid, name, sector, config):
        self.db.execute("INSERT OR REPLACE INTO tenants VALUES(?,?,?,?)",
                        (tid, name, sector, json.dumps(config)))
        self.db.commit()
    def tenant(self, tid):
        row = self.db.execute("SELECT name,sector,config FROM tenants WHERE id=?", (tid,)).fetchone()
        return None if not row else {"name": row[0], "sector": row[1], "config": json.loads(row[2])}
    def record_inbound(self, tid, wamid, sender, body) -> bool:
        try:
            self.db.execute("INSERT INTO inbound VALUES(?,?,?,?)", (tid, wamid, sender, body))
            self.db.commit(); return True
        except sqlite3.IntegrityError:
            return False
    def enqueue(self, tid, recipient, body):
        self.db.execute("INSERT INTO outbox(tenant_id,recipient,body) VALUES(?,?,?)", (tid, recipient, body))
        self.db.commit()
    def claim_outbox(self, tid, worker="worker-1"):
        self.db.execute("UPDATE outbox SET status='pending',worker_id=NULL WHERE tenant_id=? AND status='processing' AND locked_until IS NOT NULL AND locked_until < datetime('now')",(tid,))
        row=self.db.execute("SELECT id,recipient,body FROM outbox WHERE tenant_id=? AND status='pending' AND attempts<5 ORDER BY id LIMIT 1",(tid,)).fetchone()
        if not row: return None
        cur=self.db.execute("UPDATE outbox SET status='processing',attempts=attempts+1,worker_id=?,locked_until=datetime('now','+5 minutes') WHERE id=? AND status='pending'",(worker,row[0]))
        self.db.commit()
        return row if cur.rowcount==1 else None
    def pending_outbox(self, tid):
        return self.db.execute(
            "SELECT recipient,body FROM outbox WHERE tenant_id=? AND status='pending'", (tid,)).fetchall()

def faq_answer(tenant: dict, text: str) -> str:
    cfg, t = tenant["config"], _norm(text)
    for rule in cfg.get("faq", []):
        if any(_norm(k) in t for k in rule["keywords"]):
            return rule["answer"]
    if "cancel" in t:
        return cfg.get("cancel_answer", "Entendido, una persona te ayuda a cancelar.")
    if any(k in t for k in ("cita", "agendar", "reserva", "turno")):
        return cfg.get("booking_answer", "Con gusto. ¿Qué servicio y qué día prefieres?")
    return cfg.get("fallback", "Gracias por escribir. Una persona del equipo te atiende enseguida.")

def process_message(store: Store, tenant_id: str, wamid: str, sender: str, text: str):
    tenant = store.tenant(tenant_id)
    if tenant is None:
        return {"status": "rejected_unknown_tenant"}
    answer = faq_answer(tenant, text)
    try:
        with store.db:
            store.db.execute("INSERT INTO inbound VALUES(?,?,?,?)", (tenant_id, wamid, sender, text))
            store.db.execute("INSERT INTO outbox(tenant_id,recipient,body) VALUES(?,?,?)",
                             (tenant_id, sender, answer))
    except Exception:
        return {"status": "duplicate_ignored"}
    return {"status": "queued", "answer": answer}
