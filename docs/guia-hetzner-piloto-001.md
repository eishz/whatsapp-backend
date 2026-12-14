# Guía de instalación Hetzner — Piloto 001 Restaurante Apolo

Implementado por **Aladín** (14/12/26). **Preparación solamente: nada
desplegado, ningún gasto hecho.** Ejecutar solo con autorización de Ztein.

## 0. Antes de gastar un real
- [ ] Rotar el verify token expuesto en el historial público de GitHub
      (Meta for Developers → app → WhatsApp → Configuration). El viejo
      queda inservible; nunca pasarlo por chat.
- [ ] Tener a mano, solo en el servidor: `WHATSAPP_VERIFY_TOKEN` (nuevo),
      `WHATSAPP_APP_SECRET`, `WHATSAPP_ACCESS_TOKEN`, `phone_number_id`
      del número de WhatsApp Business.
- [ ] Dominio/subdominio con DNS apuntando al servidor (Meta exige
      webhook HTTPS con certificado válido).

## 1. Servidor
1. Crear VPS Hetzner (Ubuntu 24.04, el más pequeño alcanza para el
   piloto), clave SSH, firewall: solo 22 (SSH), 80 y 443 abiertos.
   Nunca exponer 8000 ni 5432 a internet (compose los ata a localhost).
2. Instalar Docker Engine + plugin Compose (repo oficial Docker).
3. Crear usuario sin root para operar; deshabilitar login SSH por clave
   únicamente.

## 2. Código y secretos
```bash
git clone https://github.com/eishz/whatsapp-backend.git
cd whatsapp-backend
git checkout fase1-seguridad-mvp   # rama de trabajo, no main
cp .env.example .env
chmod 600 .env
# Editar .env SOLO en el servidor: tokens Meta, TENANT_BY_PHONE=
# <phone_number_id>:restaurante-apolo, OWNER_PHONE, ADMIN_TOKEN largo
# aleatorio, POSTGRES_PASSWORD largo aleatorio. Nunca subir .env.
```

## 3. Arranque (migraciones automáticas)
```bash
docker compose up -d --build
docker compose ps            # db healthy, api y worker corriendo
docker compose logs -f api   # entrypoint: alembic upgrade head + seed
curl -s http://127.0.0.1:8000/health   # {"status":"ok","db":"ok"}
```
- El entrypoint corre `alembic upgrade head` antes de servir; con
  `SEED_APOLO=1` siembra el menú ficticio (idempotente). Tras el primer
  arranque puede ponerse `SEED_APOLO=0`.
- El worker (`app.outbox_worker`) envía respuestas y avisos desde la
  cola persistente con reintentos; sin token configurado no pierde
  mensajes: quedan `pending`.

## 4. HTTPS y webhook Meta
1. Proxy inverso con TLS automático (Caddy recomendado):
   `tu-dominio → reverse_proxy 127.0.0.1:8000`.
2. Meta for Developers → WhatsApp → Configuration → Webhook:
   URL `https://tu-dominio/webhook`, verify token = el de `.env`,
   suscribir el campo `messages`.
3. Verificación esperada: Meta hace GET y la API responde el challenge;
   firma HMAC inválida = 403.

## 5. Prueba de aceptación con Ztein (primer cliente)
1. Ztein escribe al número del Restaurante Apolo: `cardápio`.
2. Elige item y cantidad, `finalizar`, nombre, `retirada` o `entrega`
   + dirección, revisa resumen y responde `sim`.
3. Debe recibir confirmación con número de pedido y total; el teléfono
   `OWNER_PHONE` recibe el aviso de pedido nuevo.
4. Consultar admin (solo desde el servidor o túnel SSH):
   `curl -H "X-Admin-Token: $ADMIN_TOKEN" http://127.0.0.1:8000/admin/restaurante-apolo/orders`
5. Repetir el `sim`: no debe crearse un segundo pedido.

## 6. Operación y respaldo
- Logs: `docker compose logs api worker db` (sin secretos en logs).
- Respaldo BD: `docker compose exec db pg_dump -U apolo apolo > respaldo.sql`
  y copiar fuera del servidor; probar restauración antes de vender.
- Actualizar: `git pull` en la rama, `docker compose up -d --build`
  (migraciones corren al arrancar). Nunca editar la BD a mano.
- Apagar: `docker compose down` (los datos quedan en el volumen
  `pg-data`; `down -v` los borra: prohibido sin respaldo verificado).

## Limitaciones honestas de esta preparación
- Docker y PostgreSQL reales **no** se probaron en el entorno de
  Aladín (no hay Docker instalado): compose validado como YAML y
  migraciones/seed probados sobre SQLite. Primera corrida real en
  Hetzner es parte de la prueba de aceptación.
- Envío real Cloud API no probado: requiere claves de Ztein.
- Admin es API JSON con token; panel web visual es trabajo posterior.
