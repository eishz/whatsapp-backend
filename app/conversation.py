"""Conversación guiada multi-sector: agenda y pedidos, estado por tenant+cliente.

Flujo agenda: servicio -> horario -> confirmación (reserva transaccional).
Flujo pedido: producto -> cantidad -> confirmación.
Config por tenant: {"services":[...], "slots":[...], "products":[...],
"resource":"principal"} — sirve barbería, médico, restaurante, ropa, bicicletería.
Sin IA: determinista, auditable, sin inventar precios ni horarios.
"""
from . import agenda

def _ensure(store):
    store.db.executescript("""
    CREATE TABLE IF NOT EXISTS conversations(tenant_id TEXT, customer TEXT,
      flow TEXT, step TEXT, data TEXT, PRIMARY KEY(tenant_id,customer));
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,
      tenant_id TEXT, customer TEXT, product TEXT, qty INTEGER,
      status TEXT DEFAULT 'received', UNIQUE(tenant_id,customer,product,qty,status));
    """); store.db.commit()

import json
def _get(store,tid,cust):
    _ensure(store)
    r=store.db.execute("SELECT flow,step,data FROM conversations WHERE tenant_id=? AND customer=?",(tid,cust)).fetchone()
    return (r[0],r[1],json.loads(r[2])) if r else (None,None,{})
def _set(store,tid,cust,flow,step,data):
    store.db.execute("INSERT OR REPLACE INTO conversations VALUES(?,?,?,?,?)",
                     (tid,cust,flow,step,json.dumps(data))); store.db.commit()
def _clear(store,tid,cust):
    store.db.execute("DELETE FROM conversations WHERE tenant_id=? AND customer=?",(tid,cust)); store.db.commit()

def _pick(options,text):
    t=text.strip().lower()
    for i,o in enumerate(options,1):
        if t==str(i) or o.lower() in t: return o
    return None
def _menu(title,options):
    return title+"\n"+"\n".join(f"{i}. {o}" for i,o in enumerate(options,1))

def handle(store,tenant_id,customer,text):
    tenant=store.tenant(tenant_id)
    if tenant is None: return {"status":"rejected_unknown_tenant"}
    cfg=tenant["config"]; t=text.strip().lower()
    flow,step,data=_get(store,tenant_id,customer)
    if t in ("cancelar","salir","humano","persona"):
        _clear(store,tenant_id,customer)
        return {"status":"handoff" if t in ("humano","persona") else "cancelled",
                "answer":"Te paso con una persona del equipo." if t in ("humano","persona")
                         else "Listo, cancelé el proceso. ¿En qué más te ayudo?"}
    if flow is None:
        if any(k in t for k in ("cita","agendar","reserva","turno")) and cfg.get("services"):
            _set(store,tenant_id,customer,"agenda","service",{})
            return {"status":"asking","answer":_menu("¿Qué servicio necesitas?",cfg["services"])}
        if any(k in t for k in ("pedido","comprar","orden")) and cfg.get("products"):
            _set(store,tenant_id,customer,"order","product",{})
            return {"status":"asking","answer":_menu("¿Qué producto quieres?",cfg["products"])}
        return {"status":"no_flow","answer":cfg.get("fallback","Gracias por escribir. Una persona te atiende.")}
    if flow=="agenda" and step=="service":
        s=_pick(cfg["services"],text)
        if not s: return {"status":"asking","answer":_menu("Elige un número de servicio:",cfg["services"])}
        _set(store,tenant_id,customer,"agenda","slot",{"service":s})
        return {"status":"asking","answer":_menu(f"{s}. ¿Qué horario prefieres?",cfg.get("slots",[]))}
    if flow=="agenda" and step=="slot":
        slot=_pick(cfg.get("slots",[]),text)
        if not slot: return {"status":"asking","answer":_menu("Elige un número de horario:",cfg.get("slots",[]))}
        data["slot"]=slot; _set(store,tenant_id,customer,"agenda","confirm",data)
        return {"status":"asking","answer":f"Confirmo: {data['service']} el {slot}. Responde SÍ para reservar o NO para cancelar."}
    if flow=="agenda" and step=="confirm":
        _clear(store,tenant_id,customer)
        if t not in ("sí","si","s","ok","confirmo"):
            return {"status":"cancelled","answer":"Sin problema, no reservé nada."}
        r=agenda.book(store,tenant_id,cfg.get("resource","principal"),customer,
                      data["slot"],data["service"],
                      idempotency_key=f"conv:{customer}:{data['slot']}:{data['service']}")
        if r["status"] in ("confirmed","duplicate_ignored"):
            return {"status":"booked","answer":f"✅ Reserva confirmada: {data['service']} el {data['slot']}."}
        return {"status":"slot_taken","answer":"Ese horario ya fue tomado. Escribe 'agendar' para elegir otro."}
    if flow=="order" and step=="product":
        p=_pick(cfg["products"],text)
        if not p: return {"status":"asking","answer":_menu("Elige un número de producto:",cfg["products"])}
        _set(store,tenant_id,customer,"order","qty",{"product":p})
        return {"status":"asking","answer":f"{p}. ¿Cuántas unidades? (1-99)"}
    if flow=="order" and step=="qty":
        if not t.isdigit() or not 1<=int(t)<=99:
            return {"status":"asking","answer":"Dime una cantidad entre 1 y 99."}
        data["qty"]=int(t); _set(store,tenant_id,customer,"order","confirm",data)
        return {"status":"asking","answer":f"Confirmo pedido: {data['qty']} x {data['product']}. Responde SÍ o NO."}
    if flow=="order" and step=="confirm":
        _clear(store,tenant_id,customer)
        if t not in ("sí","si","s","ok","confirmo"):
            return {"status":"cancelled","answer":"Pedido cancelado, no se cobró nada."}
        try:
            with store.db:
                store.db.execute("INSERT INTO orders(tenant_id,customer,product,qty) VALUES(?,?,?,?)",
                                 (tenant_id,customer,data["product"],data["qty"]))
        except Exception:
            pass  # pedido idéntico ya recibido: no duplicar
        return {"status":"ordered","answer":f"✅ Pedido recibido: {data['qty']} x {data['product']}. Te confirmamos pago y entrega."}
    _clear(store,tenant_id,customer)
    return {"status":"reset","answer":"Empecemos de nuevo: escribe 'agendar' o 'pedido'."}
