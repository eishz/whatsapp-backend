"""Agenda transaccional básica: sin doble reserva, aislada por tenant.

Un recurso (profesional, mesa, bahía de taller...) solo puede tener una
cita confirmada por horario y tenant. Cancelar libera el horario.
La clave de idempotencia evita duplicar si el cliente repite la solicitud.
"""
import sqlite3

def _ensure(store):
    store.db.executescript("""
    CREATE TABLE IF NOT EXISTS appointments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
      resource TEXT NOT NULL, customer TEXT NOT NULL, starts_at TEXT NOT NULL,
      service TEXT, status TEXT NOT NULL DEFAULT 'confirmed',
      idempotency_key TEXT NOT NULL, UNIQUE(tenant_id, idempotency_key));
    CREATE UNIQUE INDEX IF NOT EXISTS appointments_no_double
      ON appointments(tenant_id, resource, starts_at) WHERE status='confirmed';
    """); store.db.commit()

def book(store, tenant_id, resource, customer, starts_at, service="", idempotency_key=None):
    _ensure(store)
    if store.tenant(tenant_id) is None:
        return {"status": "rejected_unknown_tenant"}
    key = idempotency_key or f"{customer}:{resource}:{starts_at}"
    try:
        with store.db:
            cur = store.db.execute(
                "INSERT INTO appointments(tenant_id,resource,customer,starts_at,service,idempotency_key)"
                " VALUES(?,?,?,?,?,?)", (tenant_id, resource, customer, starts_at, service, key))
        return {"status": "confirmed", "appointment_id": cur.lastrowid}
    except sqlite3.IntegrityError:
        row = store.db.execute(
            "SELECT id FROM appointments WHERE tenant_id=? AND idempotency_key=?",
            (tenant_id, key)).fetchone()
        if row: return {"status": "duplicate_ignored", "appointment_id": row[0]}
        return {"status": "slot_taken"}

def cancel(store, tenant_id, appointment_id, customer):
    """Solo el dueño de la cita, dentro de su tenant, puede cancelarla."""
    _ensure(store)
    cur = store.db.execute(
        "UPDATE appointments SET status='cancelled' WHERE id=? AND tenant_id=? AND customer=? AND status='confirmed'",
        (appointment_id, tenant_id, customer)); store.db.commit()
    return {"status": "cancelled" if cur.rowcount == 1 else "not_found_or_not_owner"}

def list_appointments(store, tenant_id, customer=None):
    _ensure(store)
    q = "SELECT id,resource,starts_at,service,status FROM appointments WHERE tenant_id=?"
    args = [tenant_id]
    if customer: q += " AND customer=?"; args.append(customer)
    return store.db.execute(q + " ORDER BY starts_at", args).fetchall()
