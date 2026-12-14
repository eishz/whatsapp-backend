# Apolo WhatsApp Agent — Fase 1

Rama de trabajo: `fase1-seguridad-mvp` (sin tocar v0.1 congelada en `main`).
Estado: **v0.2.0-alpha.2 subida a GitHub** — núcleo multi-cliente y multi-sector construido y probado. Pendiente: PostgreSQL, envío real por Cloud API, piloto controlado y despliegue en Hetzner.

> Último desarrollo creado por **Aladín** (agente principal de Ztein).

## Qué incluye
- Secretos solo por variables de entorno (`.env.example` sin valores).
- Validación de firma Meta HMAC-SHA256 con comparación constante.
- Idempotencia por tenant + wamid.
- Aislamiento por tenant_id, perfiles multi-sector (barbería, centro médico, restaurante, almacén de ropa, bicicletería y más).
- Motor FAQ configurable, conversación guiada y solicitud de cita, derivación a humano.
- Bandeja de salida (outbox) persistente.
- Envío Cloud API simulable (`app/sender.py`): transporte inyectable, fake para pruebas, adaptador real con token solo por entorno. Fallo temporal reintenta (máx. 5), permanente falla, ambiguo NO reenvía a ciegas.
- Agenda transaccional (`app/agenda.py`): sin doble reserva por tenant+recurso+horario, repetición idempotente, cancelar libera y solo el dueño cancela.
- Panel humano y Docker listo para Hetzner (`Dockerfile`, `docker-compose.yml`).
- Tests: **24/24 OK**.

## Pendiente antes de producción / antes de vender
1. **Rotar el token expuesto** en el historial del repositorio público (prioridad de seguridad).
2. PostgreSQL.
3. Prueba real de envío por Cloud API con Meta.
4. Comprar servidor Hetzner y desplegar.
5. Piloto controlado con un negocio de Toledo.

## Versionado (regla Ztein 2026-12-14)
Cada cambio se anota en GitHub como versión numerada (versión 1, 2, 3...) con historial, para poder regresar a una versión anterior si hace falta. Nunca sobrescribir sin dejar versión anterior recuperable.
Cada trabajo se firma: creado, modificado o implementado por **Aladín**, según la labor, para saber quién hizo qué parte.

## Alcance comercial
Multi-cliente y multi-sector: restaurante, barbería, médicos, almacén de ropa, bicicletería y cualquier negocio que necesite agente de WhatsApp. Despliegue futuro en servidor Hetzner comprado por Ztein cuando el agente esté listo, con base de datos.

## Historial
### v0.2.0-alpha.2 (2026-12-14)
- Conversación guiada multi-sector, panel humano y Docker para Hetzner.
- Tests: 24/24 OK.
- Implementado por Aladín.

### v0.2.0-alpha.1 (2026-12-14, trabajo nocturno)
- Envío Cloud API simulable y agenda transaccional sin doble reserva.
- Tests: 18/18 OK. Reporte: `docs/reporte-noche-2026-12-14.md`.
- Implementado por Aladín.
