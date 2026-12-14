"""Worker outbox persistente Piloto 001 — implementado por Aladín (F5).

Reclama filas de `outbox_messages` con claim atómico (UPDATE condicional,
rowcount==1) para que dos workers nunca envíen el mismo mensaje.
Reintentos solo ante fallo transitorio, con backoff exponencial y tope;
ambiguo NO se reenvía a ciegas (queda 'ambiguous' para revisión humana);
permanente queda 'failed'. Sin credenciales en código: el transporte se
inyecta (FakeTransport en tests, CloudApiTransport por entorno en prod).

Uso prod:  python -m app.outbox_worker
Env: DATABASE_URL, WHATSAPP_ACCESS_TOKEN, TENANT_BY_PHONE
     ("phone_number_id:tenant_id,..." — se invierte para enviar por tenant).
"""
import os
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update

from .models import OutboxMessage, make_session_factory
from .sender import AmbiguousError, CloudApiTransport, PermanentError, TransientError

MAX_ATTEMPTS = 5
LOCK_SECONDS = 300


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    """SQLite devuelve naive; Postgres aware. Normaliza a aware UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def recover_expired(session, now=None):
    """Libera claims vencidos (worker caído) sin tocar enviados."""
    now = now or _now()
    rows = session.scalars(select(OutboxMessage).where(
        OutboxMessage.status == "processing")).all()
    freed = 0
    for row in rows:
        if _aware(row.locked_until) is None or _aware(row.locked_until) < now:
            row.status = "pending"
            row.worker_id = None
            row.locked_until = None
            freed += 1
    if freed:
        session.commit()
    return freed


def claim_next(session, worker="worker-1", now=None, tenant_id=None):
    """Claim atómico de la fila pendiente más antigua lista para enviar."""
    now = now or _now()
    recover_expired(session, now)
    q = select(OutboxMessage.id).where(
        OutboxMessage.status == "pending",
        OutboxMessage.attempts < MAX_ATTEMPTS,
        or_(OutboxMessage.next_attempt_at.is_(None),
            OutboxMessage.next_attempt_at <= now.replace(tzinfo=None)
            if session.bind.dialect.name == "sqlite" else
            OutboxMessage.next_attempt_at <= now),
    ).order_by(OutboxMessage.id)
    if tenant_id:
        q = q.where(OutboxMessage.tenant_id == tenant_id)
    job_id = session.scalar(q.limit(1))
    if job_id is None:
        return None
    cur = session.execute(
        update(OutboxMessage)
        .where(OutboxMessage.id == job_id,
               OutboxMessage.status == "pending")
        .values(status="processing", worker_id=worker,
                attempts=OutboxMessage.attempts + 1,
                locked_until=now + timedelta(seconds=LOCK_SECONDS)))
    session.commit()
    if cur.rowcount != 1:  # otro worker ganó la carrera: no duplicar
        return None
    return session.get(OutboxMessage, job_id)


def _finish(session, job, worker, **fields):
    cur = session.execute(
        update(OutboxMessage)
        .where(OutboxMessage.id == job.id,
               OutboxMessage.status == "processing",
               OutboxMessage.worker_id == worker)
        .values(locked_until=None, worker_id=None, **fields))
    session.commit()
    return cur.rowcount == 1


def process_once(session, transport_for, worker="worker-1", now=None,
                 backoff_base_seconds=30):
    """Procesa un mensaje. transport_for(tenant_id) -> transporte o None.

    Sin transporte configurado la fila vuelve a 'pending' sin gastar
    intento real de envío (attempts se revierte): nunca se pierde ni
    se marca enviada sin enviar.
    """
    now = now or _now()
    job = claim_next(session, worker=worker, now=now)
    if job is None:
        return {"status": "empty"}
    transport = transport_for(job.tenant_id)
    if transport is None:
        _finish(session, job, worker, status="pending",
                attempts=max(job.attempts - 1, 0),
                last_error="no_transport_configured")
        return {"status": "no_transport", "id": job.id}
    try:
        result = transport.send_text(job.recipient, job.body)
    except AmbiguousError:
        _finish(session, job, worker, status="ambiguous",
                last_error="ambiguous")
        return {"status": "ambiguous_no_retry", "id": job.id}
    except PermanentError:
        _finish(session, job, worker, status="failed",
                last_error="permanent")
        return {"status": "failed", "id": job.id}
    except TransientError:
        if job.attempts >= MAX_ATTEMPTS:
            _finish(session, job, worker, status="failed",
                    last_error="transient_exhausted")
            return {"status": "failed", "id": job.id}
        delay = backoff_base_seconds * (2 ** (job.attempts - 1))
        _finish(session, job, worker, status="pending",
                last_error="transient",
                next_attempt_at=now + timedelta(seconds=delay))
        return {"status": "retry_scheduled", "id": job.id,
                "delay_seconds": delay}
    provider_id = ""
    if isinstance(result, dict):
        msgs = result.get("messages") or [{}]
        provider_id = msgs[0].get("id", "") if msgs else ""
    _finish(session, job, worker, status="sent", provider_id=provider_id,
            last_error=None, next_attempt_at=None)
    return {"status": "sent", "id": job.id, "provider_id": provider_id}


def drain(session, transport_for, worker="worker-1", limit=100, **kw):
    """Procesa hasta `limit` mensajes listos; devuelve conteo por estado."""
    counts = {}
    for _ in range(limit):
        r = process_once(session, transport_for, worker=worker, **kw)
        counts[r["status"]] = counts.get(r["status"], 0) + 1
        if r["status"] in ("empty", "no_transport"):
            break
    return counts


def transport_factory_from_env(env=None):
    """Transporte real por tenant desde entorno; None si falta config."""
    env = os.environ if env is None else env
    token = env.get("WHATSAPP_ACCESS_TOKEN", "")
    phone_by_tenant = {}
    for pair in env.get("TENANT_BY_PHONE", "").split(","):
        if ":" in pair:
            phone, tenant = pair.split(":", 1)
            phone_by_tenant[tenant.strip()] = phone.strip()
    cache = {}

    def transport_for(tenant_id):
        if not token or tenant_id not in phone_by_tenant:
            return None
        if tenant_id not in cache:
            cache[tenant_id] = CloudApiTransport(
                token, phone_by_tenant[tenant_id])
        return cache[tenant_id]

    return transport_for


def main():  # pragma: no cover - bucle de producción
    factory = make_session_factory(
        os.environ.get("DATABASE_URL", "sqlite:///apolo.db"))
    transport_for = transport_factory_from_env()
    poll = float(os.environ.get("OUTBOX_POLL_SECONDS", "5"))
    worker = os.environ.get("WORKER_ID", "worker-1")
    while True:
        session = factory()
        try:
            counts = drain(session, transport_for, worker=worker)
        finally:
            session.close()
        if counts.get("empty") or counts.get("no_transport"):
            time.sleep(poll)


if __name__ == "__main__":  # pragma: no cover
    main()
