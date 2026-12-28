"""A página do visor que abre sem servidor: HTML, CSS, JS e, se pedido, o motor, tudo num arquivo, com as respostas prontas em `window.FORJA_OFFLINE`.

Quem decide o que entra e calcula cada resposta é `visor.exportar`; aqui só se monta e se grava. O que não dá encerra o comando com o motivo, e nada fica gravado."""
import base64
import os
import re
import sys

from .visor_cache import em_json


def motor(web):
    """`modelo.wasm` em base64, para a página exportada desenhar sem servidor."""
    f = web / 'modelo.wasm'
    dado = f.read_bytes() if f.is_file() and (web / 'modelo.js').is_file() else b''
    if not dado.startswith(b'\0asm'):
        sys.exit(f'nada foi gravado: --com-malha precisa de modelo.js e de um modelo.wasm válido em {web}')
    return base64.b64encode(dado).decode()


def pagina(web, com_malha=False):
    """(antes dos dados, depois dos dados) do HTML com o CSS e o JS dentro. Os scripts vão para o fim do corpo, porque `defer` não vale para script sem arquivo.
    `comparar.js` entra sempre antes de `app.js`, e `comparar.css` depois dos outros estilos, mesmo que o HTML não os cite. O HTML do disco não muda."""
    ler = lambda nome: (web / nome).read_text(encoding='utf8') if re.fullmatch(r'[\w-]+\.(css|js)', nome) and (web / nome).is_file() else sys.exit(f'a página pede {nome}, que não está em {web}')
    atributo = lambda tag, k: (re.search(rf"""\b{k}\s*=\s*["']?([^"'\s>]+)""", tag, re.I) or [None, None])[1]
    if not (web / 'index.html').is_file():
        sys.exit(f'falta a página: {web}/index.html')
    scripts, estilos = [], []                                           # [(arquivo ou None, código, é módulo)], [arquivo]

    def estilo(m):
        if (atributo(m[0], 'rel') or '').lower() != 'stylesheet':
            return ''                                                   # ícone e afins: a página não depende deles
        return embute(atributo(m[0], 'href').removeprefix('./').removeprefix('/'))

    def embute(nome):
        estilos.append(nome)
        css = ler(nome)
        if re.search(r"""@import|url\(\s*["']?(?!data:|#)|</style""", css, re.I):
            sys.exit('o CSS puxa outro arquivo, e a página sozinha não o teria')
        return f'<style>{css}</style>'

    def script(m):
        fonte = (atributo(m[1], 'src') or '').removeprefix('./').removeprefix('/') or None
        js = ler(fonte) if fonte else m[2]
        scripts.append((fonte, js, atributo(m[1], 'type') == 'module'))
        return ''

    html = (web / 'index.html').read_text(encoding='utf8')
    html = re.sub(r'<script\b([^>]*)>(.*?)</script\s*>', script, html, flags=re.I | re.S)
    html = re.sub(r'<link\b[^>]*>', estilo, html, flags=re.I)
    html = re.sub(r'''<meta\b(?=[^>]*content-security-policy)(?:"[^"]*"|'[^']*'|[^>"'])*>''', '', html, flags=re.I)     # a do servidor barra script embutido
    regra = "default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'" + " 'wasm-unsafe-eval'" * com_malha + "; connect-src data: blob:; base-uri 'none'; form-action 'none'"
    html, tem = re.subn(r'<head\b[^>]*>', lambda m: f'{m[0]}<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{regra}">', html, count=1, flags=re.I)
    if 'comparar.css' not in estilos and (web / 'comparar.css').is_file():
        html = re.sub(r'</head\s*>', lambda m: embute('comparar.css') + m[0], html, count=1, flags=re.I)
    antes = next((x for x in scripts if x[0] == 'comparar.js'), None) or ('comparar.js', ler('comparar.js'), False) if (web / 'comparar.js').is_file() else None
    if antes:
        scripts = [x for x in scripts if x is not antes]
        i = next((i for i, x in enumerate(scripts) if x[0] == 'app.js'), len(scripts))
        scripts.insert(i, antes)
    if com_malha and 'modelo.js' not in {x[0] for x in scripts}:
        sys.exit('nada foi gravado: --com-malha precisa que index.html carregue modelo.js')
    for fonte, js, _ in scripts:
        if re.search(r'''^\s*(import\b\s*[\w{*"']|export\b.*\bfrom\b)|\bimport\s*\(''', js, re.M):
            sys.exit(f'{fonte or "um script da página"} importa outro arquivo, e a página sozinha não o teria')
    tipo = ' type="module"' if any(x[2] for x in scripts) else ''       # módulo espera a página inteira: misturado com script comum, a ordem mudaria
    scripts = [f'<script{tipo}>' + re.sub(r'<(/script|!--)', r'\\x3C\1', x[1], flags=re.I) + '</script>' for x in scripts]
    corte = html.lower().rfind('</body')
    if not tem or corte < 0:
        sys.exit('index.html precisa de <head> e </body>')
    return html[:corte], '\n'.join(scripts) + html[corte:]


# as câmeras de um clipe têm as mesmas medidas: a página guarda uma vez e devolve a cada cena antes de o app ler
REPARTE = b"<script>{const o=window.FORJA_OFFLINE;for(const k in o){const c=o[k],d=c.medidas_de;if(d){c.metricas=o[d].metricas;c.eventos=o[d].eventos;delete c.medidas_de}}}</script>\n"


def gravar(destino, respostas, partes, *, cabe, teto, reparte):
    """Escreve a página: `partes` de `pagina`, com as `respostas`, [(endereço, função que calcula)], no meio. Uma por vez, direto no arquivo, que só troca o antigo depois de inteiro.
    `cabe(n)` encerra se não há disco para mais n bytes, `teto` limita os bytes das respostas, e `reparte` põe o script que devolve as medidas em comum às câmeras."""
    antes, depois = partes
    seguro = lambda b: b.replace(b'<', b'\\u003c').replace('\u2028'.encode(), b'\\u2028').replace('\u2029'.encode(), b'\\u2029')     # em JSON, < só aparece dentro de texto
    primeira, escrito, meio = {}, 0, destino.with_name(f'.{destino.name}.{os.getpid()}')
    try:
        with meio.open('wb') as f:
            f.write(antes.encode() + b'<script>window.FORJA_OFFLINE={')
            for n, (chave, conta) in enumerate(respostas):
                try:
                    r = conta()
                except (Exception, SystemExit) as x:
                    if not chave.startswith('/api/detalhe'):
                        sys.exit(f'nada foi gravado: {chave}: {x or type(x).__name__}')
                    r = dict(metricas=[], eventos=[], avisos=[f'sem detalhe: {x}'])
                if chave.startswith('/api/cena'):
                    medidas = em_json([r['metricas'], r['eventos']])
                    dona, iguais = primeira.setdefault(chave.rpartition('&')[0], (chave, medidas))
                    if dona != chave and iguais == medidas:             # só o que é igual byte a byte deixa de ser repetido
                        r = {k: v for k, v in r.items() if k not in ('metricas', 'eventos')} | dict(medidas_de=dona)
                dado = seguro(em_json(r))
                escrito += len(dado)
                if escrito > teto:
                    sys.exit(f'nada foi gravado: a página passaria de {teto / 1e6:.0f} MB. Peça menos em --vistas ou --amostra')
                cabe(len(dado))
                f.write((b',\n' if n else b'') + seguro(em_json(chave)) + b':')
                f.write(dado)
                if chave.startswith(('/api/cena', '/api/modelo')):
                    print(f'{chave.partition("?")[2]}: {len(dado) / 1e6:.1f} MB', flush=True)
            f.write(b'};</script>\n' + (REPARTE if reparte else b'') + depois.encode())
        meio.replace(destino)
    finally:
        meio.unlink(missing_ok=True)
