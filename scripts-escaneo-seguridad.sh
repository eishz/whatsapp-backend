#!/bin/bash
# Escaneo automatizado de seguridad — implementado por Aladín
# Uso: bash scripts-escaneo-seguridad.sh
set -e
cd "$(dirname "$0")"
VENV=../.venv-sec
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q bandit pip-audit
echo "== Bandit (código Python) =="
"$VENV/bin/bandit" -r app -ll || true
echo "== pip-audit (dependencias) =="
"$VENV/bin/pip-audit" -r requirements.txt || true
echo "== Secretos en código (patrones) =="
grep -rnE "(api_key|secret|token|password)\s*=\s*['\"][^'\"]{8,}" app/ || echo "Sin secretos hardcodeados detectados"
