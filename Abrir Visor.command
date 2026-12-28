#!/bin/sh
# Abre o visor da Forja neste Mac. Ctrl+C encerra o servidor que esta janela iniciou.
cd "$(dirname "$0")" || exit 1
OFFLINE=".cache/visor/Visor.html"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/visor.XXXXXX") || exit 1
pid=

limpar() {
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && wait "$pid" 2>/dev/null
  rm -rf "$TMP"
}
trap limpar EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

abrir() {  # Brave se houver, senão o navegador padrão
  open -a "Brave Browser" "$1" 2>/dev/null || open "$1" || echo "Não consegui abrir o navegador. Abra à mão: $1"
}

importar() {  # o único .fantome da raiz entra no catálogo da mesma tela; falha só avisa
  set -- ./*.fantome
  [ -f "$1" ] || return 0
  if [ "$#" -ne 1 ]; then
    echo "Há $# arquivos .fantome na raiz. Nenhum foi importado: use o botão Importar."
    return 0
  fi
  nome=$(printf '%s' "${1#./}" | od -An -v -tx1 | tr -d ' \n' | sed 's/../%&/g')
  [ "${#nome}" -le 160 ] || nome=skin.fantome
  codigo=$(curl -sS --noproxy '*' --max-time 180 -H 'Content-Type: application/octet-stream' --data-binary "@$1" \
    -o "$TMP/pacote" -w '%{http_code}' "http://127.0.0.1:$porta/api/fantome?nome=$nome" 2>"$TMP/curl")
  if [ "$codigo" = 200 ] && ! grep -q '"skins":\[\]' "$TMP/pacote"; then
    echo "Pacote ${1#./} disponível em Skins, filtro Minhas skins."
  else
    echo "AVISO: não importei ${1#./}. O catálogo continua disponível."
    cat "$TMP/pacote" "$TMP/curl" 2>/dev/null
    echo
  fi
}

pausar() {
  if [ -t 0 ]; then printf 'Enter fecha esta janela. '; read -r _; fi
}

falhar() {
  echo "$1"
  pausar
  exit 1
}

bloqueado() {
  echo "O sistema não permitiu usar a rede local (Operation not permitted)."
  echo "Abra o Abrir Visor.command pelo Finder ou por um Terminal comum, fora de sandbox."
  if [ -f "$OFFLINE" ]; then
    echo "Abrindo a mesma tela com as cenas guardadas. Sem o servidor não dá para importar .fantome nem ver o que não foi guardado."
    abrir "file://$PWD/$OFFLINE"
  else
    echo "Não há cenas guardadas nesta cópia."
  fi
  pausar
  exit 1
}

pedir() {  # caminho, destino
  curl -sS --noproxy '*' --max-time 2 -D "$TMP/cab" -o "$2" "http://127.0.0.1:$porta$1" 2>"$TMP/curl"
}

atual() {  # a tela servida é a deste projeto, e o servidor não é mais velho que o código
  for f in forja/visor_web/*.js forja/visor_web/*.css forja/visor_web/index.html; do
    u=/${f##*/}
    [ "$u" = /index.html ] && u=/
    pedir "$u" "$TMP/arq" && cmp -s "$TMP/arq" "$f" || return 1
  done
  marca=".cache/visor/servidor-$porta"
  [ ! -f "$marca" ] || [ -z "$(find forja -name '*.py' -newer "$marca" 2>/dev/null)" ]
}

sondar() {  # -> estado: visor (atual), livre, outro ou bloqueado
  if pedir /app.js "$TMP/app"; then
    estado=outro
    if grep -qi '^Server: visor' "$TMP/cab" && atual; then estado=visor; fi
  else
    rc=$?
    if grep -q 'Operation not permitted' "$TMP/curl"; then estado=bloqueado
    elif [ "$rc" -eq 7 ]; then estado=livre
    else estado=outro
    fi
  fi
}

porta=8765
while [ "$porta" -le 8774 ]; do
  sondar
  case $estado in
    bloqueado) bloqueado ;;
    visor)
      echo "O visor já está rodando em http://127.0.0.1:$porta/ (Ctrl+C na janela dele encerra)."
      set -- ./*.fantome
      [ -f "$1" ] && echo "Nenhum .fantome foi enviado a este servidor, que já estava rodando. Use o botão Importar, ou encerre o visor e abra de novo."
      abrir "http://127.0.0.1:$porta/"
      pausar
      exit 0 ;;
    outro)
      echo "A porta $porta está ocupada por outro serviço ou por um visor de outra versão."
      porta=$((porta + 1))
      continue ;;
  esac

  mkdir -p .cache/visor && : >"$TMP/marca"
  ./f visualizar --porta "$porta" --sem-abrir 2>"$TMP/erro" &
  pid=$!
  voltas=0
  while kill -0 "$pid" 2>/dev/null && [ "$voltas" -lt 60 ]; do
    sondar
    [ "$estado" = bloqueado ] && bloqueado
    if [ "$estado" = visor ] && kill -0 "$pid" 2>/dev/null; then
      echo "Visor pronto em http://127.0.0.1:$porta/"
      echo "Deixe esta janela aberta. Ctrl+C encerra."
      cp -p "$TMP/marca" ".cache/visor/servidor-$porta" 2>/dev/null
      importar
      abrir "http://127.0.0.1:$porta/"
      wait "$pid"
      rc=$?
      pid=
      cat "$TMP/erro"
      [ "$rc" -eq 0 ] || falhar "O visor parou (código $rc)."
      exit 0
    fi
    voltas=$((voltas + 1))
    sleep 0.5
  done

  if kill -0 "$pid" 2>/dev/null; then
    cat "$TMP/erro"
    falhar "O visor não respondeu na porta $porta a tempo."
  fi
  wait "$pid" 2>/dev/null
  pid=
  if grep -q 'Operation not permitted' "$TMP/erro"; then cat "$TMP/erro"; bloqueado; fi
  if grep -q 'Address already in use' "$TMP/erro"; then porta=$((porta + 1)); continue; fi
  cat "$TMP/erro"
  falhar "O visor não iniciou. Veja a mensagem acima. Num clone novo, rode ./preparar.sh."
done
falhar "Sem porta livre entre 8765 e 8774."
