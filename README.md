# Apolo WhatsApp Agent — Fase 1

Rama de trabajo propuesta: `fase1-seguridad-mvp` (sin tocar v0.1 congelada).
Estado: núcleo local construido y probado; pendiente subir a GitHub, PostgreSQL, envío Cloud API y piloto.

## Qué incluye
- Secretos solo por variables de entorno (`.env.example` sin valores).
- Validación de firma Meta HMAC-SHA256 con comparación constante.
- Idempotencia por tenant + wamid.
- Aislamiento por tenant_id, perfiles barbería y centro médico.
- Motor FAQ configurable y solicitud de cita, derivación a humano.
- Bandeja de salida (outbox) persistente.
- Tests: firma válida/inválida, duplicados, aislamiento, tenant desconocido, cita. 4/4 OK.

## Pendiente antes de producción
Rotar token expuesto, PostgreSQL, envío por Cloud API con reintentos, agenda real, panel, 22 pruebas de aceptación, piloto controlado.

## Versionado (regla Ztein 2026-12-14)
Cada cambio se anota en GitHub como versión numerada (versión 1, 2, 3...) con historial, para poder regresar a una versión anterior si hace falta. Nunca sobrescribir sin dejar versión anterior recuperable.

## Alcance comercial
Multi-cliente y multi-sector: restaurante, barbería, médicos, almacén de ropa, bicicletería y cualquier negocio que necesite agente de WhatsApp. Despliegue futuro en servidor Hetzner comprado por Ztein cuando el agente esté listo, con base de datos.

## v0.2.0-alpha.1 (2026-12-14, trabajo nocturno)
- Envío Cloud API simulable (`app/sender.py`): transporte inyectable, fake para pruebas, adaptador real con token solo por entorno. Fallo temporal reintenta (máx. 5), permanente falla, ambiguo NO reenvía a ciegas.
- Agenda transaccional (`app/agenda.py`): sin doble reserva por tenant+recurso+horario, repetición idempotente, cancelar libera y solo el dueño cancela.
- Tests: 18/18 OK. Reporte: `docs/reporte-noche-2026-12-14.md`.
