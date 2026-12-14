# Piloto 001 Restaurante Apolo — F1+F2

Implementado por **Aladín** (14/12/26), sin reconstruir el núcleo existente.

## Qué quedó
- `app/models.py`: SQLAlchemy 2, PostgreSQL-ready. Tablas tenants, categories,
  products (price_cents entero BRL, check >= 0), customers, orders (estados
  draft/pending_confirmation/confirmed/preparing/ready/completed/cancelled),
  order_items. Aislamiento tenant con FK compuestas: order_items no puede
  apuntar a orden/producto de otro tenant; orders no a cliente de otro tenant.
- `app/catalog.py`: CRUD catálogo filtrado siempre por tenant_id, validación
  de precio entero, seed idempotente Restaurante Apolo pt-BR
  (frango 2200, carne 2500, marmita pequena 1800, grande 2300,
  refrigerante 600, suco 700 centavos).
- `alembic/` + `alembic.ini`: migración inicial e3db99e45774 verificada con
  upgrade head. DATABASE_URL por entorno; sin credenciales en código.
- `tests/test_catalogo_pedidos.py`: 6 tests nuevos.

## Verificación
- Suite completa: 30/30 OK (24 existentes + 6 nuevos), SQLite en tests.
- Migración inicial aplicada en SQLite temporal: 6 tablas + alembic_version.

## Limitaciones honestas
- PostgreSQL real no probado en este entorno (sin servidor); modelos y
  migración son compatibles, falta upgrade contra Postgres en Hetzner.
- El núcleo webhook (app/core.py, SQLite) aún no usa estos modelos: la
  integración conversacional de pedidos es la fase siguiente (F3).
- Sin panel/API administrativa todavía (F4). Nada subido a GitHub en esta tarea.
