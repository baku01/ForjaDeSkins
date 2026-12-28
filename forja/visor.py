"""Visualizador local: qualquer skin e clipe do jogo no navegador, com as métricas no quadro que se vê. `./f visualizar`.

Só atende esta máquina (127.0.0.1) e não altera jogo, projeto nem pacote. O `.fantome` importado vale até o comando encerrar. A imagem e as métricas da cena vêm de `visor_render`; as medidas a mais, de `visor_acervo`.
O catálogo de skins e clipes é o da base local (`lol.sqlite`), com os nomes em português do cliente instalado, mais as skins dos pacotes importados (`visor_pacote`), no fim.

  GET /api/catalogo                                 {skins: [{id, id_riot, campeao, nome, nome_en, slot, tipo, croma, forma, indisponivel}], patch, avisos, cobertura}
                                                    `tipo` é campeao, forma ou outro. `indisponivel` diz por que a skin não toca, ou é null; as rotas abaixo respondem 422 com o mesmo motivo
  GET /api/clipes?id=zed/0                          {clipes: [{nome, acao, toca}]}, o Run primeiro. `toca` é o clipe simples que um composto mostra
  GET /api/cena?id=zed/0&clipe=Run&vista=lateral    a cena de `visor_render.cena`, conferida
  GET /api/previa?id=zed/0&clipe=Run&vista=lateral  a mesma cena sem imagens, contornos nem medidas da imagem, com `caixa` e `foco`: `visor_render.previa`. Sai em menos de um segundo, para abrir junto com o modelo
  GET /api/modelo?id=zed/0&clipe=Run                a malha, os ossos e as texturas da mesma cena, para `modelo.js` desenhar no navegador: `visor_modelo.modelo`, conferido. Sem ele a página usa as imagens da cena
  GET /api/detalhe?id=zed/0&clipe=Run               {total, folha, metricas, eventos, avisos} de visor_render.detalhe e visor_acervo.detalhe
  GET /api/vivo                                     {projetos: [{nome, titulo}], aviso?}: os projetos em trabalho, para a prévia ao vivo. `aviso` diz o que fazer sem nenhum. Vem de `visor_vivo`, que só lê
  GET /api/vivo?projeto=NOME                        {nome, titulo, revisao, estado, aviso, skin, alterado, clipe, texturas, efeitos, mudancas, mudancas_total, pendentes}, sempre lido na hora. `alterado` é null sem mudança para comparar. `skin` é a ficha da revisão, com id mod-vivo<digest>-ch/slot, que serve nas rotas acima. `mudancas` é tudo o que mudou, com onde ver ou por que não dá: contrato em `visor_vivo`
  GET /api/vivo?projeto=NOME&vez=N                  {vez, total, mudancas}: uma gravação inteira, quando `mudancas_total` passa do que veio no estado
  GET /api/vivo/textura?projeto=..&revisao=..&id=.. PNG; /api/vivo/efeito, com os mesmos parâmetros: {quadros, fps, avisos}. O id é o que a lista da revisão deu, nunca um caminho
  POST /api/fantome?nome=x.fantome[&base=zed/0]     corpo: os bytes do pacote, em application/octet-stream -> {skins, avisos}. As skins passam a valer nas rotas acima pelo id delas, mod-<hash>-zed/0
`./f visualizar --fantome x.fantome` já abre com o pacote. Com `--exportar` e sem `--amostra`, a página põe o pacote ao lado da skin que ele substitui.
`./f visualizar --ao-vivo NOME` abre a tela já nesse projeto, /?vivo=NOME, no servidor que já estiver nesta porta ou num novo. Abre uma vez: depois, quem acompanha as gravações é a página.
`./f visualizar --exportar ARQUIVO.html --amostra zed/0:Run,viego/0:Run` grava uma página só, que abre sem servidor: as respostas acima, pelo endereço exato, ficam em `window.FORJA_OFFLINE`, com `vistas`, as câmeras gravadas (todas, ou as de `--vistas`), e `vista`, a que abre.
Erro é sempre {erro: texto}: 400 pedido errado, 403 de fora desta máquina, 404 não existe, 408 e 411 a 415 envio de pacote recusado, 422 este clipe ou pacote não dá e por quê, 500 falhou, 503 ocupado ou peça ausente, 504 ainda calculando (peça de novo: a conta segue).
"""
import http.client
import importlib
import json
import math
import os
import re
import shlex
import shutil
import sys
import threading
import unicodedata
import webbrowser
from functools import lru_cache
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlsplit

from . import projeto, visor_catalogo, visor_exportacao, visor_http
from .base import banco
from .estudo import campeoes
from .referencias.busca import _locais
from .visor_cache import em_json, limpo as _limpo
from .visor_catalogo import ACOES, FORMAS, HASH, cobertura as _cobertura, em_ordem as _em_ordem, grafos_herdados as _grafos_herdados, toca as _toca      # noqa: F401  há nomes que só outros usam
from .visor_exportacao import REPARTE                                  # noqa: F401  nome antigo, que outros usam
from .visor_http import Erro, Memoria, parametros as _parametros

WEB = Path(__file__).with_name('visor_web')
VISTAS = ('lateral', 'frente', 'costas', '3q', 'jogo', 'lado', 'topo',        # as de `visor_render.VISTAS`; de foto-frente em diante, as direções de `imagens.VISTAS`
          'foto-frente', 'foto-costas', 'foto-lado', 'foto-jogo', 'reta', 'verso', 'direita', 'cima')
PRIMEIRAS = ('tronco', 'arco', 'agora', 'maximo')
TIPOS = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.woff2': 'font/woff2', '.wasm': 'application/wasm'}
AMOSTRA = 'zed/0:Run,viego/0:Run,kayn/0:Run,sett/0:Run,jax/0:Run,rengar/0:Run,leesin/0:Run,diana/0:Run'
PACOTE_MAX = 128 << 20                                                  # bytes de um .fantome
PAGINA_MAX = 250_000_000                                                # bytes da página exportada: acima disso o navegador sofre para abrir
LIVRE_MIN = 1_000_000_000                                               # bytes que ficam livres no disco


# ------------------------------------------------------------------ catálogo
@lru_cache(1)
def _skins():
    """{id: ficha} de toda skin da base: as dos campeões, cromas inclusive, depois as das formas e por fim as dos outros atores. A que não dá para tocar fica na lista e diz por quê."""
    if not banco.BANCO.is_file():
        raise Erro(503, 'falta a base lol.sqlite. Com o jogo instalado, rode ./f base catalogo')
    patch = (banco.consultar("SELECT valor FROM meta WHERE chave='patch'") or [{}])[0].get('valor') or 'desconhecido'
    nomes, _, _, fonte = _locais(patch, 'pt_BR')
    L = banco.consultar('SELECT s.ch,s.skin,s.id,s.nome,s.chroma,s.grafo,s.tem_malha,k.papel,k.wad FROM skins s JOIN campeoes k ON k.ch=s.ch')
    try:
        wads = campeoes()
    except SystemExit:
        wads = {}
    herdados = _grafos_herdados([x for x in L if not x['grafo'] and x['wad'] in wads], wads)
    tocam = {x['grafo'] for x in banco.consultar('SELECT DISTINCT grafo FROM clipes WHERE anm IS NOT NULL')}
    return visor_catalogo.fichas(L, nomes, wads, herdados, tocam), patch, [fonte['aviso']] if fonte.get('aviso') else []


def catalogo():
    S, patch, avisos = _skins()
    pacotes = [dict(tipo=S[x['base']].get('tipo', 'campeao') if x['base'] in S else 'campeao', id_riot=None, nome_en=None, indisponivel=None) | x for x in _peca('visor_pacote', 'fichas')]
    return dict(skins=[{k: v for k, v in x.items() if k != 'grafo'} for x in S.values()] + pacotes, patch=patch, avisos=avisos, cobertura=_cobertura(S.values()))


def _ficha(ident):
    if not re.fullmatch(r'(mod-[0-9a-z]{4,64}-)?[a-z0-9_]{1,40}/\d{1,5}', ident):
        raise Erro(400, 'id é personagem/slot, como zed/0')
    if ident.startswith('mod-'):
        x = _peca('visor_pacote', 'obter', ident)
        return x.ficha if x else _falta(f'o pacote de {ident} não está aberto. Importe o .fantome de novo')
    return _skins()[0].get(ident) or _falta(f'não há skin {ident} no catálogo')


def _falta(texto):
    raise Erro(404, texto)


@lru_cache(256)
def _clipes(grafo):
    """{nome exato: ficha} dos clipes que tocam alguma animação, na ordem da lista."""
    L = banco.consultar('SELECT c.clipe,c.categoria,c.anm,c.filhos,a.arquivo FROM clipes c LEFT JOIN anms a ON a.anm=c.anm WHERE c.grafo=?', grafo)
    return visor_catalogo.clipes(L)


@lru_cache(32)
def _clipes_do_pacote(ident):                                           # o id leva o hash do pacote: o conteúdo dele não muda
    return _em_ordem(_peca('visor_render', 'clipes_pacote', ident).values())


def _clipes_de(ident):
    f = _ficha(ident)
    if f.get('indisponivel'):
        raise Erro(422, f'{f["nome"]} não toca aqui: {f["indisponivel"]}')
    return _clipes_do_pacote(ident) if f.get('pacote') else _clipes(f['grafo'])


def clipes(ident):
    return dict(clipes=list(_clipes_de(ident).values()))


def _clipe(ident, nome):
    return visor_catalogo.achar(_clipes_de(ident), nome) or _falta(f'{ident} não tem o clipe {nome[:80]!r}')


# ------------------------------------------------------------------ cena e detalhe
def _peca(modulo, funcao, *args, **k):
    try:
        m = importlib.import_module(f'{__package__}.{modulo}')
    except ModuleNotFoundError as x:
        if x.name != f'{__package__}.{modulo}':
            raise
        raise Erro(503, f'{modulo} não está nesta instalação') from None
    return getattr(m, funcao)(*args, **k)


def _series(L, total, avisos):
    """Só passa a métrica que tem um valor por quadro original: fora disso ela andaria fora de sincronia no player."""
    r, vistas, fora = [], set(), []
    for x in L or []:
        if len(x['valores']) != total:
            fora.append(x['nome'])
        elif x['id'] not in vistas:
            vistas.add(x['id'])
            r.append(x)
    if fora:
        avisos.append(f'{len(fora)} métricas de fora, sem um valor para cada um dos {total} quadros: ' + ', '.join(fora[:5]) + (' e outras' if len(fora) > 5 else ''))
    return r


def _no_clipe(L, total, avisos):
    """Eventos que o player consegue pôr na linha do tempo. O que o arquivo não diz continua dito:
    `fim_desconhecido` marca o ponto que só tem início, e `fim_original` guarda o fim que passa do clipe."""
    num = lambda v: isinstance(v, (int, float)) and math.isfinite(v)
    r, sem, fora = [], 0, 0
    for x in map(_limpo, L):
        a, b = x.get('inicio'), x.get('fim')
        if not num(a):
            sem += 1
        elif not 0 <= a < total or num(b) and b < a:
            fora += 1
        elif not num(b):
            r.append(x | dict(fim=a, fim_desconhecido=True))
        else:
            r.append(x | dict(fim=max(a, total - 1), fim_original=b) if b >= total else x)
    if sem:
        avisos.append(f'{sem} eventos sem instante de início, fora da linha do tempo')
    if fora:
        avisos.append(f'{fora} eventos de fora: começam além dos {total} quadros ou terminam antes de começar')
    return list({json.dumps(x, sort_keys=True): x for x in r}.values())


def _pedido(c):
    """O nome pedido, para visor_render saber a ação quando a folha só tem hash."""
    return dict(pedido=c['nome']) if HASH.fullmatch(c['toca']) and c['nome'] != c['toca'] else {}


def _composto(c):
    return [f'{c["nome"]} é composto no jogo. Aqui toca {c["toca"]}'] if c['toca'] != c['nome'] else []


def cena(ident, clipe, vista):
    return _da_vista('cena', ident, clipe, vista, ('imagens', 'eixos'))


def previa(ident, clipe, vista):
    r = _da_vista('previa', ident, clipe, vista, ('eixos',))
    if any(len(r[k]) != 4 or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in r[k]) for k in ('caixa', 'foco')) or len(r['projecao']['desloca']) != len(r['quadros']):
        raise Erro(500, 'prévia incoerente: caixa ou projeção')
    return r


def _da_vista(peca, ident, clipe, vista, por_quadro):
    ficha, c = _ficha(ident), _clipe(ident, clipe)
    r = dict(_peca('visor_render', peca, ident, c['toca'], vista, **_pedido(c)))
    avisos = list(r.get('avisos') or [])
    n = len(r['quadros'])
    if not n or any(len(r[k]) != n for k in por_quadro) or not all(0 <= q < r['total'] for q in r['quadros']):
        raise Erro(500, f'{peca} incoerente: {n} quadros, ' + ', '.join(f'{len(r[k])} {k}' for k in por_quadro) + f', total {r["total"]}')
    M = {x['id']: x for x in _series(r.get('metricas'), r['total'], avisos)}
    if faltam := [k for k in PRIMEIRAS if k not in M]:
        avisos.append('sem medida de ' + ', '.join(faltam))
    avisos += _composto(c)
    return r | dict(id=ident, nome=ficha['nome'], clipe=c['nome'], toca=c['toca'], vista=vista, metricas=[M.pop(k) for k in PRIMEIRAS if k in M] + list(M.values()), eventos=r.get('eventos') or [], avisos=avisos)


def modelo(ident, clipe):
    c = _clipe(ident, clipe)
    r = dict(_peca('visor_modelo', 'modelo', ident, c['toca']))
    n = len(r['quadros'])
    if not n or len(r['visibilidade']) != n or not all(0 <= q < r['total'] for q in r['quadros']) or not all(0 <= g < len(r['grupos']) for L in r['visibilidade'] for g in L):
        raise Erro(500, f'modelo incoerente: {n} quadros, {len(r["visibilidade"])} listas de visibilidade, {len(r["grupos"])} grupos, total {r["total"]}')
    return r | dict(id=ident, clipe=c['nome'], avisos=list(r['avisos']) + _composto(c))


def detalhe(ident, clipe):
    """As duas fontes no relógio da cena: valem o `total` e a `folha` de visor_render. Só quando ele falha valem os do acervo, com o aviso da falha."""
    c = _clipe(ident, clipe)
    fontes, falhas = [], []
    for modulo in ('visor_render', 'visor_acervo'):
        try:
            d = _peca(modulo, 'detalhe', ident, c['toca'], **(_pedido(c) if modulo == 'visor_render' else {}))
            fontes.append((modulo, d, int(d['total']), str(d['folha'])))
        except (Exception, SystemExit) as x:                            # uma fonte que falha não esconde a outra, e fica dita
            falhas.append(f'{modulo}: ' + (f'não informou {x}' if isinstance(x, KeyError) else str(x) or type(x).__name__))
    if not fontes:
        raise Erro(503, 'sem detalhe. ' + '; '.join(falhas))
    _, _, total, folha = fontes[0]
    metricas, eventos, avisos = [], [], _composto(c)
    for modulo, d, _, f in fontes:
        if f.lower() != folha.lower():                                  # mesmo tamanho não basta: seria a medida de outro movimento
            avisos.append(f'{modulo} mediu {f}, e a cena toca {folha}. Ficou de fora')
            continue
        metricas += d.get('metricas') or []
        eventos += d.get('eventos') or []
        avisos += d.get('avisos') or []
    metricas = _series(metricas, total, avisos)
    eventos = _no_clipe(eventos, total, avisos)
    return dict(total=total, folha=folha, metricas=metricas, eventos=eventos, avisos=list(dict.fromkeys(avisos + falhas)))


# ------------------------------------------------------------------ prévia ao vivo
VIVO = re.compile(r'mod-vivo[0-9a-z]{4,60}-[a-z0-9_]{1,40}/\d{1,5}')
OPACO = re.compile(r'\w[\w.-]{0,127}', re.A)                             # revisão ou id que o servidor deu
PASTA = re.compile(r'[^./\\:][^/\\:]*')                                # nome de projeto: o de uma pasta de skins/, com espaço e acento. `visor_vivo` só abre o que está na lista dele


def _opacos(texto, *nomes):
    L = _parametros(texto, *nomes)
    if ruim := next((n for n, x in zip(nomes, L) if not (PASTA if n == 'projeto' else OPACO).fullmatch(x)), None):
        raise Erro(400, f'{ruim} inválido: use o que a lista da prévia ao vivo deu')
    return L


def vivo(texto):
    """A lista de projetos ou o estado de um. Nada fica guardado: a página pergunta de novo para saber se mudou."""
    if not texto:
        r = dict(_peca('visor_vivo', 'projetos'))
        return r if r['projetos'] or r.get('aviso') else r | dict(aviso='Nenhum projeto em skins/. Crie um com ./f iniciar, e ele aparece aqui')
    if 'vez' in dict(parse_qsl(texto)):
        return _peca('visor_vivo', 'mudancas', *_opacos(texto, 'projeto', 'vez'))
    projeto, = _opacos(texto, 'projeto')
    r = dict(_peca('visor_vivo', 'estado', projeto))
    ficha = r['skin']
    if r['estado'] not in ('pronto', 'gravando', 'erro') or r['alterado'] not in (None, 'modelo', 'animacao', 'textura', 'efeito') or not isinstance(r['revisao'], str) or ficha is not None and not VIVO.fullmatch(ficha['id']):
        raise Erro(500, 'estado da prévia ao vivo incoerente')
    if ruim := next((m['skin']['id'] for m in r.get('modelos') or () if not VIVO.fullmatch(m['skin']['id'])), None):
        raise Erro(500, f'modelo da prévia ao vivo incoerente: {ruim[:80]}')
    return {k: r[k] for k in ('nome', 'titulo', 'revisao', 'estado', 'aviso', 'skin', 'alterado', 'clipe', 'texturas', 'efeitos')} | {k: r[k] for k in ('modelos', 'varredura', 'mudancas', 'mudancas_total', 'pendentes', 'editando', 'inicial') if k in r}


def _png_vivo(*pedido):
    dado = _peca('visor_vivo', 'textura', *pedido)
    if not dado.startswith(b'\x89PNG\r\n\x1a\n'):
        raise Erro(500, 'a textura da prévia ao vivo não é PNG')
    return 'image/png', dado


# ------------------------------------------------------------------ HTTP
class Pedido(visor_http.Transporte):
    """As rotas."""

    def do_GET(self):
        self._atender(self._responder)

    def do_POST(self):
        self.close_connection, self.lido = True, False
        if urlsplit(self.path).path == '/api/fantome':
            self._atender(self._receber)
        else:
            self.send_error(501, 'só /api/fantome recebe envio')
        if not self.lido:
            self._escoar(4 * PACOTE_MAX)

    do_HEAD = do_GET

    def _receber(self):
        """Um .fantome da própria página. Site aberto em outra aba, mesmo desta máquina, não envia: a origem tem de ser esta, e o tipo do corpo obriga o navegador a perguntar antes."""
        self._desta_maquina()
        if self.headers.get('Origin') not in (None, 'http://' + self.headers['Host']) or self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin', 'none'):
            raise Erro(403, 'só a página do visualizador envia pacote')
        nome, base = _parametros(urlsplit(self.path).query, 'nome', talvez=('base',))
        _oficial(base)
        if self.headers.get('Content-Type') != 'application/octet-stream':
            raise Erro(415, 'mande os bytes do pacote em application/octet-stream')
        n = self.headers.get('Content-Length') or ''
        if self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,18}', n):
            raise Erro(411, 'falta o tamanho do pacote')
        if int(n) > PACOTE_MAX:
            raise Erro(413, f'o pacote passa de {PACOTE_MAX >> 20} MiB')
        if not self.server.importando.acquire(timeout=self.server.memoria.espera):
            raise Erro(503, 'outro pacote ainda está sendo aberto. Tente de novo')
        try:                                                            # um por vez: cada um ocupa até PACOTE_MAX de memória
            self.lido = True
            dados = self.rfile.read(int(n))
            if not dados or len(dados) != int(n):
                raise Erro(400, 'o pacote chegou vazio ou pela metade')
            return em_json(_peca('visor_pacote', 'importar', dados, re.split(r'[\\/]', nome)[-1] or 'skin.fantome', base))
        except TimeoutError:
            raise Erro(408, 'o envio parou no meio') from None
        finally:
            self.server.importando.release()

    def _responder(self):
        self._desta_maquina()
        u = urlsplit(self.path)
        guarda = self.server.memoria.pegar
        if u.path == '/api/catalogo':
            _parametros(u.query)
            return em_json(catalogo())                                  # fora da memória: cada pacote importado muda a lista
        if u.path == '/api/clipes':
            return em_json(clipes(*_parametros(u.query, 'id')))
        if u.path in ('/api/cena', '/api/previa'):
            i, c, v = _parametros(u.query, 'id', 'clipe', 'vista')
            if v not in VISTAS:
                raise Erro(400, 'vista é ' + ', '.join(VISTAS))
            c = _clipe(i, c)['nome']                                    # recusa antes de ocupar a fila
            faz = cena if u.path == '/api/cena' else previa
            return guarda((faz.__name__, i, c, v), lambda: faz(i, c, v), leve=faz is previa)
        if u.path == '/api/modelo':
            i, c = _parametros(u.query, 'id', 'clipe')
            c = _clipe(i, c)['nome']
            return guarda(('modelo', i, c), lambda: modelo(i, c), leve=True)
        if u.path == '/api/detalhe':
            i, c = _parametros(u.query, 'id', 'clipe')
            c = _clipe(i, c)['nome']
            return guarda(('detalhe', i, c), lambda: detalhe(i, c), leve=True)
        if u.path == '/api/vivo':
            return em_json(vivo(u.query))
        if u.path in ('/api/vivo/textura', '/api/vivo/efeito'):
            pedido = _opacos(u.query, 'projeto', 'revisao', 'id')
            if u.path.endswith('textura'):
                return _png_vivo(*pedido)
            return guarda(('efeito', *pedido), lambda: _peca('visor_vivo', 'efeito', *pedido), leve=True)      # a revisão está na chave: o que mudou tem outra
        nome = 'index.html' if u.path == '/' else u.path[1:]
        f = WEB / nome
        if not re.fullmatch(r'[\w-]+(\.[\w-]+)*\.[a-z0-9]+', nome, re.A) or f.suffix not in TIPOS or f.is_symlink() or not f.is_file():
            raise Erro(404, 'não existe')
        return TIPOS[f.suffix], f.read_bytes()

class Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, porta=8765, memoria=None, abrir=True):
        self.importando = threading.Lock()
        self.memoria = memoria or Memoria()                             # antes de abrir: se a porta for negada, server_close já é chamado
        super().__init__(('127.0.0.1', porta), Pedido, abrir)

    def server_close(self):
        super().server_close()
        self.memoria.fechar()

    @property
    def endereco(self):
        return f'http://127.0.0.1:{self.server_port}/'


# ------------------------------------------------------------------ pacote na linha de comando
def _oficial(base):
    if base is not None and _ficha(base).get('pacote'):
        raise Erro(400, 'base é uma skin do jogo, como zed/0')


def _abrir_pacotes(arquivos, base):
    """-> [[ficha, ...] de cada arquivo]"""
    r = []
    for x in arquivos:
        f = Path(x).expanduser()
        try:
            _oficial(base)
            if not f.is_file():
                raise ValueError('não é um arquivo')
            if f.stat().st_size > PACOTE_MAX:
                raise ValueError(f'passa de {PACOTE_MAX >> 20} MiB')
            d = _peca('visor_pacote', 'importar', f.read_bytes(), f.name, base)
        except (Erro, ValueError, OSError) as erro:
            sys.exit(f'{x}: {erro}')
        if not d['skins']:
            sys.exit(f'{x}: nenhuma skin reconhecida. ' + ' '.join(d['avisos']))
        print('\n'.join([f'{f.name}: {s["nome"]}, no lugar de {s["base"]}: {s["id"]}' for s in d['skins']] + [f'  aviso: {a}' for a in d['avisos']]), flush=True)
        r.append(d['skins'])
    return r


def _corridas(ident, base):
    """(clipe do original, clipe do pacote) que `--fantome` compara. None se não há par."""
    return visor_catalogo.corridas(_clipes_de(base), _clipes_de(ident))


def _contra_o_original(pacotes):
    """O texto de --amostra que põe cada pacote ao lado da skin que ele substitui. De pacote com várias skins vai a primeira que dá para comparar, e isso é dito."""
    r = []
    for L in pacotes:
        erros = []
        for s in L:
            try:
                par = _corridas(s['id'], s['base'])
            except (Erro, ValueError) as x:
                par = erros.append(f'{s["id"]}: {x}')
            if par:
                break
        else:
            sys.exit('nenhum clipe para comparar com o original. ' + '; '.join(erros))
        r += [f'{s["base"]}:{par[0]}', f'{s["id"]}:{par[1]}']
        print(f'comparo {s["nome"]} ({par[1]}) com {s["base"]} ({par[0]})' + (f'. O pacote tem {len(L)} skins; para outra, use --amostra' if len(L) > 1 else ''), flush=True)
    return ','.join(r)


# ------------------------------------------------------------------ página sem servidor
def _amostra(texto):
    """'zed/0:Run,viego/0:Run' -> {id: [ficha do clipe]}, na ordem pedida. Diz de uma vez tudo o que não existe."""
    r, erros = {}, []
    for x in filter(None, (y.strip() for y in texto.split(','))):
        ident, _, clipe = x.partition(':')
        try:
            c = _clipe(ident, clipe or 'Run')
            if c not in r.setdefault(ident, []):
                r[ident].append(c)
        except (Erro, ValueError) as erro:
            erros.append(f'{x}: {erro}')
    if erros or not r:
        sys.exit('\n'.join(erros) or '--amostra pede id:clipe separados por vírgula, como zed/0:Run,viego/0:Run')
    return r


def _motor():
    return visor_exportacao.motor(WEB)


def _pagina(com_malha=False):
    return visor_exportacao.pagina(WEB, com_malha)


def _cameras(vistas, vista):
    """(as pedidas, sem repetir, ou todas; a que abre a página)"""
    L = tuple(dict.fromkeys(x.strip() for x in vistas.split(',') if x.strip())) if vistas is not None else VISTAS
    if fora := [x for x in (*L, *([vista] if vista else ())) if x not in VISTAS]:
        sys.exit(f'vista desconhecida: {", ".join(fora)}. Há: ' + ', '.join(VISTAS))
    if not L or vista and vista not in L:
        sys.exit(f'--vista {vista} não está em --vistas {vistas}' if L else '--vistas pede nomes separados por vírgula, como lateral,frente')
    return L, vista or ('lateral' if 'lateral' in L else L[0])


def exportar(destino, amostra=AMOSTRA, vista=None, vistas=None, com_malha=False):
    """Grava a página autônoma, com cada clipe em todas as `vistas`. Uma cena por vez, direto no arquivo: na memória fica só a que está sendo feita. Se uma falhar, nada é gravado.
    `com_malha` põe também o motor e, uma vez por clipe, /api/modelo: a página leva a geometria e as texturas do jogo, e não é para distribuir."""
    destino = Path(destino).expanduser().absolute()
    if destino.suffix.lower() != '.html' or destino.is_dir() or not destino.parent.is_dir():
        sys.exit('--exportar pede um arquivo .html numa pasta que já existe')
    cameras, vista = _cameras(vistas, vista)
    cabe = lambda n: shutil.disk_usage(destino.parent).free - n >= LIVRE_MIN or sys.exit('nada foi gravado: o disco ficaria com menos de 1 GB livre. Libere espaço, ou peça menos em --vistas ou --amostra')
    cabe(0)
    motor = [('/modelo.wasm', lambda x=_motor(): x)] if com_malha else []       # lido já: sem ele, nem começa
    escolha, partes, inteiro = _amostra(amostra), _pagina(com_malha), catalogo()
    pares = [(i, c['nome']) for i, L in escolha.items() for c in L]
    respostas = [('vista', lambda: vista), ('vistas', lambda: cameras), ('/api/catalogo', lambda: {k: v for k, v in inteiro.items() if k != 'cobertura'} | dict(skins=[x for x in inteiro['skins'] if x['id'] in escolha]))]
    respostas += motor + [(f'/api/clipes?id={i}', lambda L=L: dict(clipes=L)) for i, L in escolha.items()]
    for i, c in pares:
        respostas += [(f'/api/cena?id={i}&clipe={c}&vista={v}', lambda i=i, c=c, v=v: cena(i, c, v)) for v in cameras] + [(f'/api/detalhe?id={i}&clipe={c}', lambda i=i, c=c: detalhe(i, c))]
        if com_malha:
            respostas.append((f'/api/modelo?id={i}&clipe={c}', lambda i=i, c=c: modelo(i, c)))
    visor_exportacao.gravar(destino, respostas, partes, cabe=cabe, teto=PAGINA_MAX, reparte=len(cameras) > 1)
    print(f'{destino}: {len(pares)} clipes em {len(cameras)} vistas, {destino.stat().st_size / 1e6:.1f} MB. Abre sem servidor' + '. Tem a geometria e as texturas do jogo: não distribua' * com_malha)
    return destino


def _sem_rede():
    """Ver não baixa nada: falta de dicionário para aqui, com o que fazer, e não no meio de uma cena."""
    os.environ['FORJA_SEM_REDE'] = '1'
    if faltam := [n for n in ('hashes.bintypes.txt', 'hashes.binfields.txt', 'hashes.binhashes.txt') if not projeto.hashes(n, baixar=False).is_file()]:
        sys.exit(f'faltam os dicionários de nomes {", ".join(faltam)}. Rode uma vez ./f referencia render zed/0 (baixa cerca de 30 MB) ou aponte FORJA_HASHES para a pasta deles')


def _projeto_vivo(a):
    """O nome da pasta pedida em --ao-vivo, como está no disco, ou None sem a opção."""
    if (pedido := getattr(a, 'ao_vivo', None)) is None:
        return None
    if juntos := [f'--{k.replace("_", "-")}' for k in ('exportar', 'amostra', 'vista', 'vistas', 'com_malha', 'fantome', 'base') if getattr(a, k, None)]:
        sys.exit(f'--ao-vivo mostra um projeto de skins/ pelo servidor, e não vale com {", ".join(juntos)}')
    r = _peca('visor_vivo', 'projetos')
    nomes, igual = [x['nome'] for x in r['projetos']], lambda x: unicodedata.normalize('NFC', x)       # o disco do Mac pode guardar o acento separado da letra
    return next((n for n in sorted(nomes, key=lambda n: n != pedido) if igual(n) == igual(pedido)), None) or sys.exit(
        f'não há projeto {pedido!r} em skins/. ' + ('Há: ' + ', '.join(nomes) if nomes else r.get('aviso') or 'Crie um com ./f iniciar'))


def _visor_aberto(porta, projeto):
    """O endereço do visor que já atende nesta porta e conhece o projeto. None se a porta está livre; se quem atende é outro, encerra e diz."""
    def pede(caminho):
        c = http.client.HTTPConnection('127.0.0.1', porta, timeout=5)
        try:
            c.request('GET', caminho)
            r = c.getresponse()
            return r.status, r.headers.get('Server', ''), r.read(PAGINA_MAX)
        finally:
            c.close()
    outra = f'Encerre-o ou use outra porta: ./f visualizar --ao-vivo {shlex.quote(projeto)} --porta {porta + 1}'
    try:
        _, quem, pagina = pede('/')
        if not quem.startswith('visor') or pagina != (WEB / 'index.html').read_bytes():
            sys.exit(f'a porta {porta} está com outro serviço, ou com um visor de outra cópia ou versão. {outra}')
        codigo, _, corpo = pede('/api/vivo')
        if codigo != 200 or projeto not in {x['nome'] for x in json.loads(corpo)['projetos']}:
            sys.exit(f'o visor da porta {porta} é antigo ou não conhece o projeto {projeto}. {outra}')
    except (ConnectionRefusedError, PermissionError, OverflowError):    # livre; o que não deixa conectar também não deixa abrir, e lá a mensagem é melhor
        return None
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as x:
        sys.exit(f'a porta {porta} está ocupada e não respondeu como o visor ({type(x).__name__}). {outra}')
    return f'http://127.0.0.1:{porta}/'


def _sem_sobra():
    """No macOS o alocador guarda, ocupado, muito do que o Python já soltou, e o visor parado passava de 1 GB. Isso só se muda na partida: o processo se troca por ele mesmo, com o mesmo PID.
    Sem `MallocLargeCache` ficam presos até 64 blocos grandes; com `MallocSpaceEfficient` a ocupação depois de 30 clipes caiu de 350 para 140 MB, no mesmo tempo."""
    if sys.platform == 'darwin' and 'MallocLargeCache' not in os.environ and sys.orig_argv[1:4] == ['-m', 'forja', 'visualizar']:
        os.execve(sys.executable, sys.orig_argv, os.environ | dict(MallocLargeCache='0', MallocSpaceEfficient='1'))


def visualizar(a):
    _sem_sobra()
    a.ao_vivo = _projeto_vivo(a)
    _sem_rede()
    if a.base and not a.fantome:
        sys.exit('--base vale com --fantome ARQUIVO')
    try:
        _visualizar(a, _abrir_pacotes(a.fantome or (), a.base))
    finally:
        _peca('visor_pacote', 'limpar')


def _visualizar(a, pacotes):
    if a.exportar:
        f = exportar(a.exportar, a.amostra or (_contra_o_original(pacotes) if pacotes else AMOSTRA), a.vista, a.vistas, com_malha=getattr(a, 'com_malha', False))
        return None if a.sem_abrir else webbrowser.open(f.as_uri())
    if a.amostra or a.vista or a.vistas or getattr(a, 'com_malha', False):
        sys.exit('--amostra, --vista, --vistas e --com-malha valem com --exportar ARQUIVO.html')
    projeto = getattr(a, 'ao_vivo', None)
    tela = f'?vivo={quote(projeto, safe="")}' if projeto else ''
    if projeto and a.porta and (aberto := _visor_aberto(a.porta, projeto)):
        print(f'prévia ao vivo em {aberto}{tela}  (o visualizador já estava aberto)', flush=True)
        return None if a.sem_abrir else webbrowser.open(aberto + tela)
    try:
        s = Servidor(a.porta)
    except (OSError, OverflowError) as x:
        sys.exit(f'não abri a porta {a.porta}: {x}. Tente ./f visualizar {f"--ao-vivo {shlex.quote(projeto)} " if projeto else ""}--porta {8766 if a.porta == 8765 else 8765}')
    with s:
        threading.Thread(target=lambda: _peca('visor_render', 'aquecer'), daemon=True).start()
        print(f'{"prévia ao vivo" if projeto else "visualizador"} em {s.endereco}{tela}  (Ctrl+C encerra)', flush=True)
        if not a.sem_abrir:
            webbrowser.open(s.endereco + tela)
        try:
            s.serve_forever()
        except KeyboardInterrupt:
            print()


def registrar(cmd):
    cmd('visualizar', visualizar, 'abre no navegador qualquer skin e clipe do jogo, com as métricas sincronizadas ao quadro. Só atende esta máquina e não altera nada',
        ('--porta', dict(type=int, default=8765)), ('--sem-abrir', dict(action='store_true', help='não abre o navegador')),
        ('--ao-vivo', dict(metavar='NOME', help='abre já neste projeto de skins/, ao lado da original, e acompanha o que for gravado. Usa o visualizador já aberto na porta, se houver')),
        ('--exportar', dict(metavar='ARQUIVO.html', help='grava uma página que abre sem servidor, só com as cenas de --amostra')), ('--amostra', dict(metavar='ID:CLIPE,...', help=f'cenas da página exportada. Sem isto, o pacote de --fantome contra o original dele, ou {AMOSTRA}')),
        ('--vista', dict(choices=VISTAS, help='a câmera que abre a página exportada. Sem isto: lateral')), ('--vistas', dict(metavar='NOME,...', help='as câmeras da página exportada. Sem isto, todas: ' + ', '.join(VISTAS))),
        ('--com-malha', dict(action='store_true', help='com --exportar: a página também desenha o modelo sem servidor. Inclui geometria e texturas locais, não distribuir')),
        ('--fantome', dict(action='append', metavar='ARQUIVO', help='abre as skins de um pacote junto com as do jogo. Pode repetir')), ('--base', dict(metavar='ID', help='a skin do jogo que o pacote substitui, quando ele não diz. Vale para todos os --fantome')), projeto=False)
