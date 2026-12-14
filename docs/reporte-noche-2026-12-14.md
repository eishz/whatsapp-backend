# Reporte noche 2026-12-14 — Agente WhatsApp v0.2.0-alpha.1

Capitán: Aladín. Calidad sobre velocidad, sin mensajes repetidos, datos seguros.
No se tocó el repo clonado, no se subió a GitHub (conector no conectado), sin secretos ni datos privados.

## Hecho esta noche
1. **Envío Cloud API simulable** (`app/sender.py`)
   - Transporte inyectable: `FakeTransport` para pruebas sin credenciales; `CloudApiTransport` real con token solo por variable de entorno.
   - Estados outbox: sent / retry (máx. 5 intentos) / failed / ambiguous.
   - Resultado ambiguo no se reenvía a ciegas: evita respuestas duplicadas al cliente.
2. **Agenda transaccional básica** (`app/agenda.py`)
   - Sin doble reserva: índice único tenant+recurso+horario para citas confirmadas.
   - Repetición de la misma solicitud: idempotente, devuelve la misma cita.
   - Cancelar libera el horario; solo el dueño, dentro de su tenant, puede cancelar.
   - Mismo horario en otro comercio: permitido (aislamiento).
3. **Esquema PostgreSQL** actualizado con appointments y anti-doble-reserva.
4. **README** documentado como v0.2.0-alpha.1.

## Tests ejecutados: 18/18 OK
`python3 -m unittest discover -s tests -v`
- Núcleo (9): firma válida/inválida/modificada/ausente/malformada, idempotencia, aislamiento tenant, tenant desconocido, cita, cancelar no crea cita, outbox un propietario, recuperación bloqueo vencido.
- Envío (4): envío una sola vez, transitorio reintenta sin duplicar, ambiguo no reenvía, permanente falla + aislamiento.
- Agenda (5): sin doble reserva, repetición idempotente, mismo horario otro tenant, cancelar libera/solo dueño, tenant desconocido.

## Pendientes para probar con Ztein
- [ ] Autorizar conector GitHub y subir rama `fase1-seguridad-mvp` como v0.2.0-alpha.1 con historial de versiones.
- [ ] Rotar token webhook expuesto en repo público y moverlo a entorno.
- [ ] Confirmar si Render corre otra versión que responde o el repo es la única verdad.
- [ ] Probar envío real con número de prueba Meta (credenciales por entorno, nunca en chat).
- [ ] PostgreSQL real en Hetzner cuando Ztein compre el servidor.
- [ ] Conversación guiada de agenda por WhatsApp (servicio → día → hora → confirmación) sobre esta agenda.
- [ ] Panel humano, plantillas fuera de ventana 24h, retención LGPD, 22 pruebas de aceptación, piloto con un comercio.
