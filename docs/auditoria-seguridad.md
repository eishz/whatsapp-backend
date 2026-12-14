# Auditoría de seguridad fase 1 — 2026-12-14
Prioridad Ztein: calidad sobre velocidad, rápido, sin mensajes repetidos, datos de clientes seguros.

## Verificado con tests 9/9
Firma válida/inválida/modificada/ausente/malformada; idempotencia tenant+wamid; aislamiento entre comercios; tenant desconocido; cita; cancelar no crea cita; outbox un solo propietario; recuperación de bloqueo vencido.

## Controles
Secretos por entorno, .env excluido, transacción atómica inbound+outbox, intentos máximos 5, bloqueo 5 min con worker_id, esquema PostgreSQL con tenant_channels único.

## Pendiente producción
Rotar token expuesto, PostgreSQL real, envío Cloud API con resultado ambiguo, agenda transaccional, logs sin datos sensibles, retención LGPD, 22 pruebas aceptación, piloto.
