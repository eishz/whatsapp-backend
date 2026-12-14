# Piloto 001 Restaurante Apolo — F5+F6 preparación

Implementado por **Aladín** (14/12/26), sobre F1–F4, sin reconstruir.
Nada desplegado, ningún gasto, nada subido a GitHub en esta tarea.

## F5 — Integración y pruebas
- **Webhook → flujo restaurante** (`app/main.py`, `create_app()`):
  firma HMAC-SHA256 sobre cuerpo original, tenant solo desde servidor
  (`TENANT_BY_PHONE`), mensajes malformados ignorados sin caer,
  respuesta al cliente encolada en `outbox_messages`
  (`customer_reply`), wamid duplicado no encola segunda respuesta.
  Tenant no registrado en BD cae al núcleo FAQ anterior.
- **Worker outbox** (`app/outbox_worker.py`): claim atómico
  (UPDATE condicional), recuperación de claims vencidos, reintento
  solo transitorio con backoff exponencial (máx. 5), ambiguo queda
  `ambiguous` sin reenvío ciego, permanente `failed`, sin transporte
  configurado la fila vuelve a `pending` sin gastar intento.
  Transporte por entorno (`WHATSAPP_ACCESS_TOKEN` + `TENANT_BY_PHONE`
  invertido); en tests, `FakeTransport`.
- **Migración** `f5f600000001`: worker_id, locked_until,
  next_attempt_at, provider_id, last_error en `outbox_messages`.
- **Corrección**: producto desactivado ya en el carrito ahora da error
  honesto en el resumen (antes podía explotar), sin pedido.
- **Tests nuevos** (`tests/test_f5_f6_webhook_outbox.py`, 16):
  webhook firmado simulado completo hasta pedido + worker enviando
  8 mensajes una sola vez, firma inválida 403, wamid duplicado;
  worker backoff/ambiguo/permanente/sin-transporte/claim único;
  **B** dos tenants mismo cliente aislados; **C** doble `sim`
  (mismo y nuevo wamid) sin duplicar, cancelar repetido;
  **D** producto desactivado bloquea confirmación, cambio de precio
  en carrito usa precio vigente al confirmar y snapshot posterior
  inmutable; **E** admin token ausente/incorrecto 401, correcto OK,
  cruce de tenant 404 sin efecto.

## F6 — Despliegue preparado (sin desplegar)
- `Dockerfile`: copia app + Alembic + entrypoint, usuario `nobody`,
  healthcheck con intervalo/timeout sobre `/health` (que ahora
  verifica BD con `SELECT 1`, 503 si falla).
- `scripts/entrypoint.sh`: `python -m alembic upgrade head` al
  arrancar, seed opcional `SEED_APOLO=1` (`app/seed.py`, idempotente,
  `OWNER_PHONE` por entorno), luego el comando del servicio.
- `docker-compose.yml`: `db` Postgres 16 con healthcheck `pg_isready`,
  `api` y `worker` esperando `service_healthy`, puertos solo en
  localhost, contraseña exigida desde `.env` (`:?` falla si falta).
- `.env.example` completo sin valores reales; `.dockerignore` excluye
  `.env`, `.venv`, tests y docs de la imagen.
- Guía paso a paso: `docs/guia-hetzner-piloto-001.md`.

## Evidencia (14/12/26, este entorno)
- Suite completa: **51/51 OK** (35 anteriores + 16 nuevos), SQLite.
- Entrypoint simulado local: migraciones hasta `f5f600000001`
  (11 tablas), seed 6 productos, arranque OK.
- Bandit severidad media/alta: **0 hallazgos** (exit 0).
- pip-audit: sin vulnerabilidades conocidas. Sin secretos en `app/`.
- `docker-compose.yml` validado como YAML (servicios api/db/worker).

## Limitaciones honestas
- **Docker no está instalado en este entorno y no hay PostgreSQL
  local**: no se pudo probar Postgres real ni `docker compose up`.
  Migraciones y flujo probados sobre SQLite; modelos y compose son
  Postgres-ready, pero la primera corrida real es en Hetzner.
- Envío real Cloud API sin probar (claves de Ztein, rotación del
  verify token expuesto sigue pendiente antes de vender).
- Worker y api corren el entrypoint (migraciones idempotentes en
  ambos); aceptable en piloto, revisar si se escala.
