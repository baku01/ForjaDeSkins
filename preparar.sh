#!/bin/sh
# Prepara tudo depois de clonar: ambiente Python, dependências e núcleo em Rust. Pode rodar de novo sem medo.
set -e
cd "$(dirname "$0")"
command -v cargo >/dev/null || { echo "Falta o Rust. Instale em https://rustup.rs e rode de novo."; exit 1; }
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Precisa de Python 3.11 ou mais novo (PYTHON=/caminho ./preparar.sh)"; exit 1; }
# venv comum; se o Python do sistema vier sem pip (acontece no Homebrew), usa o uv
if [ ! -e .venv ] && ! "$PY" -m venv .venv 2>/dev/null; then
  rm -rf .venv
  command -v uv >/dev/null || { echo "Este Python nao consegue criar um ambiente com pip. Instale o uv (https://docs.astral.sh/uv) ou outro Python e rode de novo."; exit 1; }
  uv venv --quiet --python "$PY" .venv
fi
V=.venv/bin/python; [ -x "$V" ] || V=.venv/Scripts/python.exe
if ! "$V" -c 'import numpy, PIL, cv2; raise SystemExit(tuple(map(int, cv2.__version__.split(".")[:2])) < (4, 10))' 2>/dev/null; then
  if "$V" -m pip --version >/dev/null 2>&1; then "$V" -m pip install --quiet --disable-pip-version-check -r requirements.txt
  else uv pip install --quiet --python "$V" -r requirements.txt; fi
fi
./construir_nucleo.sh
./f base restaurar
./f testar forja base construcao varredura visor   # o que depende desta máquina. Todas, uns 6 minutos: ./f testar
./f diagnostico --instalacao
