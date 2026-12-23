#!/bin/sh
# Atalho: ./f <comando>
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python.exe
PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 exec "$PY" -m forja "$@"
