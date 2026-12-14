# Guía de instalación para un cliente nuevo (multi-sector)

1. **Datos del negocio:** nombre, sector, horarios, servicios/productos, preguntas frecuentes, recurso a reservar (silla, mesa, profesional, bahía).
2. **Número WhatsApp:** número del negocio en WhatsApp Business Platform (Meta), verificar negocio, obtener phone_number_id. Nunca compartir tokens por chat.
3. **Configuración tenant:** crear tenant con su config (services/slots/products/faq), canal en tenant_channels.
4. **Servidor Hetzner:** VPS con Docker, `docker compose up -d`, proxy HTTPS, `.env` solo en el servidor, backups de PostgreSQL.
5. **Webhook Meta:** URL HTTPS /webhook, token de verificación nuevo (rotado), suscribir mensajes.
6. **Prueba piloto:** mensajes reales de prueba, agenda, pedido, derivación a humano, duplicados, aislamiento.
7. **Capacitación:** panel humano, cómo tomar/cerrar conversaciones, qué no pedir por WhatsApp (datos clínicos, contraseñas, pagos fuera de canal seguro).
8. **Salida a venta:** precio, contrato simple, soporte, retención de datos LGPD y borrado a pedido.
