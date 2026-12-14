#!/bin/sh
# Arranque Piloto 001 — implementado por Aladín (F6).
# Migraciones antes de servir; seed solo si SEED_APOLO=1.
set -e
python -m alembic upgrade head
if [ "$SEED_APOLO" = "1" ]; then
  python -m app.seed
fi
exec "$@"
