"""Catálogo por tenant + seed Restaurante Apolo — implementado por Aladín.

CRUD siempre filtrado por tenant_id (nunca por id solo): un tenant no
puede leer ni modificar productos/categorías de otro. Precios en
centavos enteros BRL.
"""
from sqlalchemy import select

from .models import Category, Product, Tenant

APOLO_TENANT_ID = "restaurante-apolo"

# Menú ficticio pt-BR, precios de ensayo en centavos.
APOLO_MENU = [
    ("prato-feito-frango", "Prato feito com frango", 2200, "Almoços"),
    ("prato-feito-carne", "Prato feito com carne", 2500, "Almoços"),
    ("marmita-pequena", "Marmita pequena", 1800, "Marmitas"),
    ("marmita-grande", "Marmita grande", 2300, "Marmitas"),
    ("refrigerante", "Refrigerante", 600, "Bebidas"),
    ("suco", "Suco", 700, "Bebidas"),
]


def _validate_price(price_cents):
    if not isinstance(price_cents, int) or isinstance(price_cents, bool) or price_cents < 0:
        raise ValueError("price_cents debe ser entero >= 0 (centavos BRL)")


def create_category(session, tenant_id, name, sort_order=0):
    cat = Category(tenant_id=tenant_id, name=name.strip(), sort_order=sort_order)
    session.add(cat); session.flush()
    return cat


def list_categories(session, tenant_id, only_active=True):
    q = select(Category).where(Category.tenant_id == tenant_id)
    if only_active:
        q = q.where(Category.active.is_(True))
    return list(session.scalars(q.order_by(Category.sort_order, Category.id)))


def create_product(session, tenant_id, sku, name, price_cents, category_id=None,
                   description="", available=True, sort_order=0):
    _validate_price(price_cents)
    if category_id is not None:
        cat = session.scalar(select(Category).where(
            Category.tenant_id == tenant_id, Category.id == category_id))
        if cat is None:
            raise ValueError("categoría inexistente para este tenant")
    p = Product(tenant_id=tenant_id, sku=sku.strip(), name=name.strip(),
                price_cents=price_cents, category_id=category_id,
                description=description, available=available, sort_order=sort_order)
    session.add(p); session.flush()
    return p


def get_product(session, tenant_id, product_id):
    return session.scalar(select(Product).where(
        Product.tenant_id == tenant_id, Product.id == product_id))


def list_products(session, tenant_id, only_available=True):
    q = select(Product).where(Product.tenant_id == tenant_id)
    if only_available:
        q = q.where(Product.available.is_(True))
    return list(session.scalars(q.order_by(Product.sort_order, Product.id)))


def update_product(session, tenant_id, product_id, **fields):
    p = get_product(session, tenant_id, product_id)
    if p is None:
        return None
    if "price_cents" in fields:
        _validate_price(fields["price_cents"])
    for key in ("name", "description", "price_cents", "available", "sort_order"):
        if key in fields:
            setattr(p, key, fields[key])
    session.flush()
    return p


def delete_product(session, tenant_id, product_id):
    p = get_product(session, tenant_id, product_id)
    if p is None:
        return False
    session.delete(p); session.flush()
    return True


def format_brl(cents: int) -> str:
    return f"R$ {cents // 100},{cents % 100:02d}"


def seed_restaurante_apolo(session):
    """Idempotente: crea tenant/categorías/productos si faltan, sin duplicar."""
    tenant = session.get(Tenant, APOLO_TENANT_ID)
    if tenant is None:
        tenant = Tenant(id=APOLO_TENANT_ID, name="Restaurante Apolo",
                        sector="restaurante", currency="BRL", locale="pt-BR")
        session.add(tenant); session.flush()
    cats = {c.name: c for c in list_categories(session, APOLO_TENANT_ID, only_active=False)}
    for i, name in enumerate(["Almoços", "Marmitas", "Bebidas"]):
        if name not in cats:
            cats[name] = create_category(session, APOLO_TENANT_ID, name, sort_order=i)
    existing = {p.sku for p in list_products(session, APOLO_TENANT_ID, only_available=False)}
    for i, (sku, name, cents, cat_name) in enumerate(APOLO_MENU):
        if sku not in existing:
            create_product(session, APOLO_TENANT_ID, sku, name, cents,
                           category_id=cats[cat_name].id, sort_order=i)
    session.commit()
    return tenant
