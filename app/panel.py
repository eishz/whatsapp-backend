"""Panel humano mínimo: cola de derivaciones por tenant, aislada.

Un humano ve solo su comercio, toma la conversación (claim único),
responde y cierra. Sin datos de otros tenants, nunca.
"""
def _ensure(store):
    store.db.executescript("""
    CREATE TABLE IF NOT EXISTS handoffs(id INTEGER PRIMARY KEY AUTOINCREMENT,
      tenant_id TEXT NOT NULL, customer TEXT NOT NULL, reason TEXT,
      status TEXT DEFAULT 'open', agent TEXT);
    """); store.db.commit()

def open_handoff(store,tenant_id,customer,reason=""):
    if store.tenant(tenant_id) is None: return {"status":"rejected_unknown_tenant"}
    _ensure(store)
    row=store.db.execute("SELECT id FROM handoffs WHERE tenant_id=? AND customer=? AND status IN ('open','taken')",
                         (tenant_id,customer)).fetchone()
    if row: return {"status":"already_open","handoff_id":row[0]}
    cur=store.db.execute("INSERT INTO handoffs(tenant_id,customer,reason) VALUES(?,?,?)",
                         (tenant_id,customer,reason[:200])); store.db.commit()
    return {"status":"open","handoff_id":cur.lastrowid}

def list_open(store,tenant_id):
    _ensure(store)
    return store.db.execute("SELECT id,customer,reason,status,agent FROM handoffs "
        "WHERE tenant_id=? AND status IN ('open','taken') ORDER BY id",(tenant_id,)).fetchall()

def take(store,tenant_id,handoff_id,agent):
    _ensure(store)
    cur=store.db.execute("UPDATE handoffs SET status='taken',agent=? WHERE id=? AND tenant_id=? AND status='open'",
                         (agent,handoff_id,tenant_id)); store.db.commit()
    return {"status":"taken" if cur.rowcount==1 else "not_available"}

def close(store,tenant_id,handoff_id,agent):
    _ensure(store)
    cur=store.db.execute("UPDATE handoffs SET status='closed' WHERE id=? AND tenant_id=? AND agent=? AND status='taken'",
                         (handoff_id,tenant_id,agent)); store.db.commit()
    return {"status":"closed" if cur.rowcount==1 else "not_owner_or_not_taken"}
