# Piloto 001 Restaurante Apolo — F3+F4

Implementado por **Aladín** (14/12/26), sobre F1+F2, sin reconstruir.

## F3 — Flujo conversacional pt-BR (`app/restaurant_flow.py`, `app/orders.py`)
- Cardápio desde catálogo persistente (precios nunca inventados), carrito
  con subtotales/total en centavos, nombre, entrega/retirada, dirección si
  entrega, resumen y confirmación explícita ('sim'/'não').
- Pedido transaccional: precio copia (snapshot) leído al confirmar;
  cambios posteriores del catálogo no alteran el pedido. ID único.
- Estados con transiciones validadas: draft → pending_confirmation →
  confirmed → preparing → ready → completed / cancelled.
- Comandos: cardápio, cancelar, humano/atendente (handoff persistente),
  meu pedido (estado). Idempotencia por wamid y doble 'sim' no duplica.
- Estado de conversación e historial persistentes por tenant+cliente.

## F4 — Operaciones (`app/admin.py`)
- Notificación al propietario solo tras guardar el pedido: fila outbox
  `owner_new_order` en la misma transacción (recipient desde
  tenant.config.owner_phone). Sin pedido confirmado, sin notificación.
- API admin `/admin/{tenant_id}/...`: pedidos (lista/detalle/estado),
  clientes, menú (ver/crear/editar precio y disponibilidad),
  conversaciones, handoffs, outbox. Auth `X-Admin-Token` contra
  `ADMIN_TOKEN` de entorno, comparación constante; sin token, deniega todo.
- Cableado en `app/main.py` (DATABASE_URL por entorno, Alembic en prod).
- Migración Alembic `f3f400000001`: conversation_states, message_logs,
  outbox_messages, handoff_records.

## Verificación
- Suite completa: **35/35 OK** (30 anteriores + 5 nuevos F3/F4), SQLite.
- `alembic upgrade head` en SQLite temporal: 10 tablas + alembic_version.
- Bandit severidad media/alta: 0 hallazgos.

## Limitaciones honestas
- PostgreSQL real aún no probado (sin servidor en este entorno).
- El webhook de `app/main.py` sigue usando el núcleo SQLite anterior;
  conectar el flujo restaurante al webhook real + envío Cloud API es el
  paso de integración/despliegue (F5/F6), con claves de Ztein.
- Outbox se encola pero el worker de envío sobre `outbox_messages` aún
  no corre; existe el sender simulable anterior.
- Admin es API JSON, sin panel web visual todavía.
- Nada subido a GitHub en esta tarea.
