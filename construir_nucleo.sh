#!/bin/sh
# Compila o núcleo em Rust e põe o módulo ao lado do pacote Python.
set -e
cd "$(dirname "$0")"
PY="${PYO3_PYTHON:-$PWD/.venv/bin/python}"
export PYO3_PYTHON="$PY" CARGO_INCREMENTAL=0
[ "$(uname)" = Darwin ] && export RUSTFLAGS="-C link-arg=-undefined -C link-arg=dynamic_lookup"
# compila em pasta temporária e apaga no fim: ~100 MB que não ficam no disco
ALVO="${CARGO_TARGET_DIR:-$(mktemp -d)}"; export CARGO_TARGET_DIR="$ALVO"
trap '[ -n "$FORJA_MANTER" ] || rm -rf "$ALVO"' EXIT
cargo build --release --lib --features python --manifest-path nucleo/Cargo.toml
# troca o arquivo em vez de escrever por cima: o macOS mata quem carregar uma biblioteca alterada no lugar
rm -f forja/forja_nucleo.abi3.so
case "$(uname)" in
  Darwin) cp "$ALVO"/release/libforja_nucleo.dylib forja/forja_nucleo.abi3.so ;;
  Linux)  cp "$ALVO"/release/libforja_nucleo.so forja/forja_nucleo.abi3.so ;;
  *)      cp "$ALVO"/release/forja_nucleo.dll forja/forja_nucleo.pyd ;;
esac
"$PY" -c "import sys; sys.path.insert(0,'.'); from forja import forja_nucleo as n; print('núcleo ok', hex(n.fnv1a('name')))"
