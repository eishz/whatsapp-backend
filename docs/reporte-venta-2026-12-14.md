# Reporte listo para vender — 2026-12-14 (trabajo nocturno)
Capitán Aladín. Base v0.2.0-alpha.1 en GitHub; esto queda local para la siguiente versión numerada.

## Hecho esta noche
- Conversación guiada multi-sector (`app/conversation.py`): agenda servicio→horario→confirmación con reserva transaccional; pedidos producto→cantidad→confirmación; cancelar/humano en cualquier paso; estado aislado por tenant+cliente; sin IA inventando precios/horarios.
- Panel humano mínimo (`app/panel.py`): cola por comercio, claim único, solo el agente dueño cierra, sin cruce entre tenants.
- Docker para Hetzner: `Dockerfile` (usuario nobody, healthcheck) + `docker-compose.yml` (API solo localhost tras proxy HTTPS, PostgreSQL 16, volúmenes, contraseña por .env).
- Guía instalación cliente: `docs/guia-instalacion-cliente.md`.
- Tests: **24/24 OK** (18 anteriores + 5 conversación + 1 panel).

## Listo para promocionar cuando Ztein decida
Demo vendible: FAQ + agenda sin doble reserva + pedidos + derivación humana, multi-cliente/multi-sector, seguridad auditada, sin mensajes repetidos.

## Falta antes de cobrar/producción (orden)
1. Rotar token expuesto y confirmar versión Render.
2. Comprar Hetzner, desplegar compose, HTTPS, backups.
3. PostgreSQL real conectado (hoy SQLite local; esquema listo).
4. Envío real Meta con número de prueba, plantillas fuera de ventana 24h.
5. Panel web visual (hoy lógica de cola probada).
6. Piloto con 1 negocio de Toledo, luego clientes.

Sin secretos ni datos privados. No se subió a GitHub en este trabajo.
