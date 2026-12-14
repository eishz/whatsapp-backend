# Seguro por defecto — estructura de Aladín

Implementado por Aladín (14/12/26), orden de Ztein.

## Escaneo automatizado
- `scripts-escaneo-seguridad.sh`: Bandit (código) + pip-audit (dependencias) + búsqueda de secretos hardcodeados. Gratis, local, sin cuenta.
- Correr antes de cada versión que se suba a GitHub.
- `.github/workflows/seguridad.yml` (implementado por Aladín, 14/12/26): el mismo escaneo corre solo en GitHub Actions, gratis, en cada push y pull request. Si aparece un problema medio/alto o un secreto, la versión queda en rojo.
- Snyk/SonarQube: opcionales con cuenta gratuita; no necesarios hoy.

## Reglas en cada prompt/desarrollo con IA
1. Validar todas las entradas (tipo, rango, longitud).
2. Consultas SQL siempre parametrizadas, nunca concatenar strings.
3. Secretos solo por variables de entorno, nunca en código ni en GitHub.
4. Firma HMAC verificada antes de procesar webhooks.
5. Idempotencia: ningún mensaje se procesa dos veces.
6. Aislamiento tenant_id en cada consulta.
7. Errores sin filtrar datos internos al cliente.
8. Tests de seguridad antes de subir versión.

## Primer escaneo (14/12/26)
- Bandit: 0 altos, 1 medio (urlopen en sender.py — URL fija de Meta, revisar esquema https), 1 bajo (try/except/pass en conversation.py — idempotencia intencional).
- pip-audit: sin vulnerabilidades conocidas en dependencias.

## Cierre del hallazgo medio (14/12/26, Aladín)
- `sender.py`: el `phone_number_id` que va en la URL ahora se valida solo dígitos; host fijo `https://graph.facebook.com`. Falso positivo B310 justificado en el código.
- Re-escaneo: Bandit 0 altos, 0 medios, 1 bajo intencional. pip-audit limpio. Pruebas: 24/24 OK.
