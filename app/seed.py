"""Seed idempotente Restaurante Apolo — implementado por Aladín (F6).
Uso: python -m app.seed   (DATABASE_URL por entorno; sin secretos en código)
"""
import json
import os

from . import catalog
from .models import Tenant, make_session_factory


def main():
    factory = make_session_factory(
        os.environ.get("DATABASE_URL", "sqlite:///apolo-piloto.db"))
    session = factory()
    try:
        catalog.seed_restaurante_apolo(session)
        owner = os.environ.get("OWNER_PHONE", "")
        if owner:
            tenant = session.get(Tenant, catalog.APOLO_TENANT_ID)
            cfg = json.loads(tenant.config or "{}")
            cfg["owner_phone"] = owner
            tenant.config = json.dumps(cfg)
            session.commit()
        print("seed ok: restaurante-apolo")
    finally:
        session.close()


if __name__ == "__main__":
    main()
