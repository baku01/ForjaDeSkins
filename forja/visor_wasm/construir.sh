#!/bin/sh
# Compila modelo.c em ../visor_web/modelo.wasm, sem biblioteca. O mesmo compilador dá os mesmos bytes.
#   forja/visor_wasm/construir.sh              grava o modelo.wasm
#   forja/visor_wasm/construir.sh --conferir   compila à parte e só compara com o que está gravado
# CLANG e WASM_LD trocam as ferramentas. Só quem mexe no C precisa delas: o .wasm vai pronto.
set -eu
aqui=$(cd "$(dirname "$0")" && pwd)
destino="$aqui/../visor_web/modelo.wasm"
CLANG=${CLANG:-/opt/homebrew/opt/llvm/bin/clang}
[ -x "$CLANG" ] || { echo "falta o clang com alvo wasm32 em $CLANG; aponte com CLANG=" >&2; exit 1; }
if [ -z "${WASM_LD:-}" ]; then
  for x in "$HOME"/.rustup/toolchains/stable-*/lib/rustlib/*/bin/gcc-ld/wasm-ld; do [ -x "$x" ] && WASM_LD=$x; done
fi
[ -x "${WASM_LD:-}" ] || { echo "falta o wasm-ld (vem no Rust estável); aponte com WASM_LD=" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$aqui"
"$CLANG" --target=wasm32 -std=c17 -O3 -ffreestanding -fno-builtin -nostdlib -fvisibility=hidden -ffp-contract=off -fno-ident \
  -mcpu=mvp -msimd128 -mbulk-memory -msign-ext -mnontrapping-fptoint -Wall -Wextra -Werror -c modelo.c -o "$tmp/modelo.o"
# pilha no começo da memória: se um dia estourar, para na hora em vez de escrever nos dados
"$WASM_LD" --no-entry --export-dynamic --export=__heap_base --import-memory --stack-first -z stack-size=65536 --strip-all -O2 "$tmp/modelo.o" -o "$tmp/modelo.wasm"
if [ "${1:-}" = --conferir ]; then
  cmp "$tmp/modelo.wasm" "$destino" && echo 'modelo.wasm confere com modelo.c'
else
  cp "$tmp/modelo.wasm" "$destino"
  echo "modelo.wasm: $(wc -c < "$destino" | tr -d ' ') bytes, $("$CLANG" --version | head -1)"
fi
