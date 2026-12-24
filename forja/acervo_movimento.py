"""Acervo de movimento: todo clipe, variante e transição de um slot, medido por peça. A série original volta do WAD só quando pedida.

  preparar(db)            cria as tabelas `idx.mov_*`
  indexar(db, slot)       mede o que falta do slot e devolve contagens
  consultar(db, slot, ..) detalhe de um clipe, peça, osso, lado e fase

`db` tem a base da Riot aberta em leitura e um banco gravável anexado como `idx`. `slot` é uma linha da tabela `skins`.
Uma medida depende só do conteúdo do ANM, do conteúdo do SKL, do ritmo do clipe e do código que calcula: essa é a chave, e slots que
coincidem nela dividem a mesma linha. `MEDIDA` assina só essa conta, `VERSAO` assina tudo o que o índice guarda. O que a base já mediu é referido, nunca copiado. A base mede cada animação uma vez, no rig de UM slot:
`propria` e `mesmo_rig` valem aqui, `outro_rig` é herdada e só indica. Vazio quer dizer desconhecido, nunca zero.
"""
import ast
import difflib
import hashlib
import json
import re
import sqlite3
import zlib
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import catalogo_partes, estudo as es, formatos as fm, medidas as md
from .anatomia import tipo_apendice
from .base import extrair as ex, medir
from .catalogo_termos import ALIAS, _nominais, normal
from .decisao import corrida, fase_visual, local, referencias, sinais
from .esqueleto import Esqueleto, orto, quat

COLUNAS = ('estado', 'amplitude', 'vel95', 'acel95', 'giro', 'torcao', 'comp_min', 'comp_max', 'pico', 'recupera_ms', 'atraso_ms', 'atraso_corr')
UNIDADES = dict(amplitude='comprimentos da peça, norma das excursões XYZ da ponta no referencial da base', vel95='comprimentos/s', acel95='comprimentos/s²',
                giro='graus, maior ângulo local entre dois quadros quaisquer do clipe, todos os pares, no osso da peça que mais gira', torcao='graus em torno do próprio eixo', comp_min='1 = repouso', comp_max='1 = repouso',
                pico='fração do clipe', recupera_ms='do pico até a última vez acima de 15 % dele. Vazio em ciclo ou se não assenta',
                atraso_ms='ponta depois da base, + = depois', atraso_corr='correlação nesse atraso')
ESTADOS = ('', 'medida', 'imovel', 'sem_trilha', 'encolhida', 'nao_finita', 'curta')
TABELAS = (
    'mov_rigs(wad TEXT, skl TEXT, fonte TEXT, rig TEXT, PRIMARY KEY(wad, skl)) WITHOUT ROWID',
    'mov_pecas(rig TEXT PRIMARY KEY, versao TEXT, dados BLOB)',
    'mov_malhas(wad TEXT, skn TEXT, rig TEXT, fonte TEXT, versao TEXT, dados BLOB, PRIMARY KEY(wad, skn, rig))',
    'mov_grafos(grafo TEXT PRIMARY KEY, fonte TEXT, versao TEXT, dados BLOB)',
    'mov_medidas(conteudo TEXT, rig TEXT, ritmo INTEGER, versao TEXT, quadros INTEGER, ciclo INTEGER, aditivo INTEGER, dados BLOB, PRIMARY KEY(conteudo, rig, ritmo)) WITHOUT ROWID',
    'mov_slots(ch TEXT, skin INTEGER, assinatura TEXT, estado TEXT, dados TEXT, PRIMARY KEY(ch, skin)) WITHOUT ROWID')
FALHAS = (KeyError, ValueError, IndexError, TypeError, OSError, AssertionError, FloatingPointError, ZeroDivisionError, np.linalg.LinAlgError)
LADOS = {'esquerdo': '_l', 'direito': '_r'}
FASES = ('clipe', 'apoio_direito', 'apoio_esquerdo')
OPCOES = ('clipe', 'osso', 'lado', 'inicio', 'fim', 'fase', 'componente')
# Os nomes de que a leitura de eventos depende não vêm do dicionário baixado.
CONHECIDOS = {fm.H(x): x for x in ('SubmeshVisibilityEventData', 'JointSnapEventData', 'ParticleEventData', 'SoundEventData', 'mStartFrame', 'mEndFrame', 'mShowSubmeshList',
                                   'mHideSubmeshList', 'mJointNameToOverride', 'mJointNameToSnapTo')}
MAX_FOLHAS, MAX_PECAS, MAX_TRS, MAX_LINHAS = 6, 3, 400, 200


# ------------------------------------------------------------------ leitura do cliente, com cache pequena
@lru_cache(2)
def _wad(caminho, _tamanho, _hora):
    return fm.Wad(caminho)


def _abrir(nome):
    """-> (Wad, assinatura do arquivo). Sem o arquivo local, (None, motivo)."""
    try:
        p = Path(es.wad_catalogo(nome))
        s = p.stat()
        return _wad(str(p), s.st_size, s.st_mtime_ns), f'{nome}:{s.st_size}:{s.st_mtime_ns}'
    except (KeyError, OSError, SystemExit) as e:
        return None, f'{type(e).__name__}: {str(e)[:80]}'


@lru_cache(1)
def _dicionario():
    """Nomes de BIN só se os arquivos já estão aqui: nada é baixado."""
    return es.nomes_bin() if all((es.hashes(f, baixar=False)).is_file() for f in es.CLASSES) else {}


def _fonte_nomes():
    """Assinatura do dicionário: sem ele, ou com outro, os nomes gravados mudam."""
    p = [es.hashes(f, baixar=False) for f in es.CLASSES]
    return [[x.stat().st_size, x.stat().st_mtime_ns] if x.is_file() else None for x in p]


def _nome(h):
    return CONHECIDOS.get(h) or _dicionario().get(h, f'{h:08x}')


def _fonte_grafo(fonte):
    return f'{fonte}|{_conteudo(json.dumps(_fonte_nomes()).encode())}'


def _hash(clipe):
    return int(clipe, 16) if re.fullmatch('[0-9a-f]{8}', clipe) else fm.H(clipe)


def _conteudo(d):
    return hashlib.blake2b(d, digest_size=8).hexdigest()


def _pacote(x):
    return zlib.compress(json.dumps(x, ensure_ascii=False, separators=(',', ':')).encode(), 9)


def _abrir_pacote(b):
    return json.loads(zlib.decompress(b))


def _simples(f):
    """Campo de BIN em JSON: hash vira nome, estrutura vira dicionário."""
    d = f.dado
    if isinstance(d, list):
        if d and isinstance(d[0], fm.Campo) and d[0].hash:
            return {_nome(x.hash): _simples(x) for x in d}
        return [_simples(x) if isinstance(x, fm.Campo) else _nome(x) if f.item == 17 and isinstance(x, int) else x for x in d if not isinstance(x, tuple)]
    if isinstance(d, bool) or d is None or isinstance(d, str):
        return d
    return round(d, 4) if isinstance(d, float) else _nome(d) if f.tipo == 17 else f'{d:016x}' if f.tipo == 18 else d


def _bin_do_grafo(db, w, grafo):
    """-> (caminho no WAD, Bin). Dois grafos da Riot têm zero à esquerda no nome (Hecarim e Kennen, Skin07.bin). Esse nome só vale se o
    arquivo tiver a entrada que a base registrou para o grafo: outro arquivo nunca entra no lugar."""
    ch, n = grafo.split('/')
    certo, outro = (f'data/characters/{ch}/animations/skin{x}.bin' for x in (n, n.zfill(2)))
    if fm.hash_caminho(certo) in w.blocos:
        return certo, fm.Bin(w.ler(certo))
    if outro == certo or fm.hash_caminho(outro) not in w.blocos:
        raise KeyError(f'BIN do grafo {grafo} fora do WAD: {certo}')
    b, r = fm.Bin(w.ler(outro)), db.execute('SELECT hash FROM grafos WHERE grafo=?', (grafo,)).fetchone()
    if r is None or r['hash'] not in {f'{e.hash:08x}' for e in b.entradas}:
        raise ValueError(f'{outro} existe, mas não tem a entrada do grafo {grafo} da base')
    return outro, b


def _ler_grafo(db, w, grafo):
    """Eventos por clipe e tamanho do grafo, direto do BIN. {hash em hexadecimal: [evento]}"""
    caminho, b = _bin_do_grafo(db, w, grafo)
    clipes, misturas, eventos = set(), 0, {}
    for e in b.entradas:
        misturas += len(fm.valor(e, 'mBlendDataTable', []) or [])
        for h, c in fm.valor(e, 'mClipDataMap', []) or []:
            clipes.add(h)
            L = []
            for _, x in fm.valor(c, 'mEventDataMap', []) or []:
                d = {_nome(y.hash): _simples(y) for y in x.dado}
                fim = d.pop('mEndFrame', None)
                L.append(dict(tipo=_nome(x.classe).removesuffix('EventData'), inicio=d.pop('mStartFrame', None) or 0,
                              fim=fim if fim is not None and fim > 0 else None, **{k: v for k, v in d.items() if v not in (None, [], '')}))
            if L:
                eventos[f'{h:08x}'] = L
    return dict(bin=caminho, clipes=sorted(f'{h:08x}' for h in clipes), misturas=misturas, eventos=eventos)


# ------------------------------------------------------------------ peças de um rig
def _lado(nome):
    return ('esquerdo' if re.search(r'(?i)(^|_)(l|left)(_|$)|left', nome) else
            'direito' if re.search(r'(?i)(^|_)(r|right)(_|$)|right', nome) else None)


def _pecas(E):
    """-> ([peça], partes do corpo sem osso reconhecido). base = osso de referência (-1 = mundo). ancorada: o primeiro trecho vai da base ao primeiro osso."""
    C, r, faltam = medir.corpo(E), [], []

    def por(nome, tipo, lado, ossos, base, metodo, ancorada=False):
        if any(x['nome'] == nome for x in r):
            nome += f'#{ossos[0]}'
        r.append(dict(nome=nome, tipo=tipo, lado=lado, ossos=[int(i) for i in ossos], base=int(base), metodo=metodo, ancorada=ancorada))

    if 'quadril' in C:
        por('quadril', 'quadril', None, [C['quadril']], -1, 'corpo')
    for nome, de, ate in (('coluna', 'quadril', 'peito'), ('cabeca', 'peito', 'cabeca')):
        if de in C and ate in C and C[de] != C[ate]:
            c, i = [], C[ate]
            while i >= 0 and i != C[de]:
                c.append(i)
                i = int(E.pai[i])
            por(nome, nome, None, c[::-1] if i >= 0 else [C[ate]], C[de], 'corpo', True)
        else:
            faltam.append(nome)
    for lado, s in LADOS.items():
        for nome, (a, b, c), base in (('braco', ('ombro', 'cotovelo', 'mao'), 'peito'), ('perna', ('coxa', 'joelho', 'pe'), 'quadril')):
            j, k = C.get(b + s), C.get(c + s)
            i = C.get(a + s, int(E.pai[j]) if j is not None else None)              # o mesmo recuo de sinais.medir_sinais
            if None in (i, j, k) or i < 0 or len({i, j, k}) < 3 or base not in C:
                faltam.append(f'{nome}_{lado}')
                continue
            por(f'{nome}_{lado}', nome, lado, [i, j, k], C[base], 'corpo')
            por(f'{c}_{lado}', c, lado, [k], j, 'corpo', True)
    usados = set(C.values())
    for c, b, metodo in catalogo_partes._grupos(E):
        n = E.nomes[c[0]]
        por(n, 'arma' if _arma(n) else tipo_apendice(n), _lado(n), c, b, metodo, len(c) == 1)
        usados.update(c)
    grupos = {}                                                                     # arma: osso com peso e nome de arma, com os filhos que também são
    for i in E.ordem:
        if _arma(E.nomes[i]) and i not in usados and i in set(E.infl):
            dono = grupos.pop(int(E.pai[i]), None)
            g = (dono or []) + [i]
            for x in g:
                grupos[x] = g
    for g in {id(g): g for g in grupos.values()}.values():
        b = int(E.pai[g[0]])
        while b >= 0 and b not in C.values():
            b = int(E.pai[b])
        por(E.nomes[g[0]], 'arma', _lado(E.nomes[g[0]]), g, b, 'arma', b >= 0)
    return r, faltam


def _arma(nome):
    return bool(sinais.ARMA.search(nome.lower().replace('elbow', '')))


class Rig:
    """Esqueleto e as contas de repouso de um conjunto de peças."""

    def __init__(self, E, pecas=None):
        self.E = E
        self.pecas, self.faltam = _pecas(E) if pecas is None else (pecas, [])
        P = self.pecas
        pos = E.bind[:, :3, 3]
        self.base = np.array([p['base'] for p in P], int)
        self.ponta = np.array([p['ossos'][-1] for p in P], int)
        self.raiz = np.array([p['base'] if p['ancorada'] or p['base'] < 0 else p['ossos'][0] for p in P], int)
        self.bases, self.qual = np.unique(self.base, return_inverse=True)
        self.trechos = np.array([(k, a, b) for k, p in enumerate(P) for c in [([p['base']] if p['ancorada'] else []) + p['ossos']] for a, b in zip(c, c[1:])] or np.zeros((0, 3)), int)
        self.repouso = self._soma(np.linalg.norm(pos[self.trechos[:, 1]] - pos[self.trechos[:, 2]], axis=1)[None])[0]
        self.comp = np.where(self.base < 0, np.maximum(pos[self.ponta, 2], .1), self.repouso)      # quadril: a altura dele em repouso
        self.membros = [(k, i) for k, p in enumerate(P) for i in p['ossos']]
        self.caminhos = []
        for p in P:
            c, i = set(p['ossos']), int(E.pai[p['ossos'][0]])
            while i >= 0 and i != p['base']:
                c.add(i)
                i = int(E.pai[i])
            if i < 0 <= p['base']:                                                 # a base não é ancestral: só contam os ossos da peça
                c = set(p['ossos'])
            self.caminhos.append(sorted(c))
        G = np.array([fm.matriz_do_osso(o) for o in E.sk.ossos])
        giro = orto(G[:, :3, :3])
        self.torce = []                                                            # (peça, osso, eixo até o próximo no espaço do osso)
        for k, p in enumerate(P):
            for a, b in zip(p['ossos'], p['ossos'][1:]):
                v = giro[a].T @ (G[b, :3, 3] - G[a, :3, 3])
                if np.linalg.norm(v) > 1e-3:
                    self.torce.append((k, a, v / np.linalg.norm(v)))

    def _soma(self, x):
        r = np.zeros((len(x), len(self.pecas)))
        np.add.at(r.T, self.trechos[:, 0], x.T)
        return r


@lru_cache(3)
def _rig(caminho, tamanho, hora, skl):
    return Rig(Esqueleto(_wad(caminho, tamanho, hora).ler(int(skl, 16))))


def _modelo(nome, skl):
    p = Path(es.wad_catalogo(nome))
    s = p.stat()
    return _rig(str(p), s.st_size, s.st_mtime_ns, skl)


# ------------------------------------------------------------------ movimento
def _pose(d, E):
    """-> dict(T, R, S locais do arquivo, W global em metros, fps do arquivo, trilha (J,), aditivo). A regra do aditivo é a de extrair.ler."""
    T, R, S, fps, tem = fm.ler_anm(d, E.sk)
    trilha = np.zeros(len(E), bool)
    trilha[tem if tem.dtype == bool else tem.astype(int)] = True
    i = np.array([j for j in np.flatnonzero(trilha) if np.linalg.norm(E.sk.ossos[j].local[:3]) > 1], int)
    aditivo = len(i) >= 5 and float((np.linalg.norm(T[0, i], axis=-1) < 1e-3).mean()) > .8
    return dict(T=T, R=R, S=S, W=es._sobre_o_repouso(E, R) if aditivo else E.fk(T, R, S), fps=float(fps), trilha=trilha, aditivo=bool(aditivo))


def _defasas(A, B, fps):
    """medidas._defasa para várias colunas de uma vez, com os mesmos cortes e a mesma recusa de pico ambíguo. -> (ms, correlação)"""
    n, p = A.shape
    ms, corr = np.full(p, np.nan), np.full(p, np.nan)
    vale = np.isfinite(A).all(0) & np.isfinite(B).all(0)
    vale[vale] = np.minimum(np.ptp(A[:, vale], axis=0), np.ptp(B[:, vale], axis=0)) > 0
    if n < 6 or not vale.any():
        return ms, corr
    A, B = A[:, vale], B[:, vale]
    m = max(0, min(max(2, int(round(.4 * fps))), n - 6))
    ini = -(m // 2)
    r = np.full((m - ini + 1, A.shape[1]), -1.)
    for k, l in enumerate(range(ini, m + 1)):
        x, y = A[max(0, -l):n - max(0, l)], B[max(0, l):n - max(0, -l)]
        if len(x) >= 6:
            x, y = x - x.mean(0), y - y.mean(0)
            r[k] = (x * y).sum(0) / np.maximum(np.sqrt((x * x).sum(0) * (y * y).sum(0)), 1e-9)
    i, q = r.argmax(0), np.arange(r.shape[1])
    topo, borda = r[i, q], np.pad(r, ((1, 1), (0, 0)), constant_values=-np.inf)
    outro = (np.round(r, 3) == np.round(topo, 3)) & (r >= borda[:-2]) & (r >= borda[2:])
    outro[i, q] = False
    bom = (topo > .3) & ~outro.any(0)
    fino = np.zeros(len(q))
    dentro = (i > 0) & (i < len(r) - 1)
    a, b = r[i[dentro] - 1, q[dentro]], r[i[dentro] + 1, q[dentro]]
    d = a - 2 * topo[dentro] + b
    fino[dentro] = np.where(d < 0, np.clip(.5 * (a - b) / np.where(d < 0, d, -1.), -.5, .5), 0.)
    ms[vale] = np.where(bom, np.round((i + ini + fino) * 1000 / fps, 1), np.nan)
    corr[vale] = np.round(topo, 3)
    return ms, corr


def _maior_giro(R, bloco=1 << 21):
    """Maior ângulo (graus) entre dois quadros quaisquer de cada osso. R (quadros, ossos, 4) -> (ossos,). Todos os pares, sem amostragem:
    saem por fatias de até `bloco` produtos (16 MB), então a memória não cresce com o quadrado do clipe."""
    q = np.ascontiguousarray(np.swapaxes(R / np.linalg.norm(R, axis=-1, keepdims=True), 0, 1))
    t, (J, n) = np.ascontiguousarray(np.swapaxes(q, 1, 2)), q.shape[:2]
    menor, passo = np.ones(J), max(1, bloco // max(J * n, 1))
    for i in range(0, n, passo):
        menor = np.minimum(menor, np.abs(q[:, i:i + passo] @ t[:, :, i:]).min((1, 2)))
    return np.degrees(2 * np.arccos(np.clip(menor, 0, 1)))


def _sinais(rig, pose, fps):
    """O movimento de cada peça quadro a quadro. D: ponta vista da base, em comprimentos da peça. v e a: alisados por 33 ms (medir.derivadas)."""
    E, W, R = rig.E, pose['W'], np.where(np.linalg.norm(pose['R'], axis=-1, keepdims=True) < 1e-6, [0., 0, 0, 1], pose['R'])
    n = len(W)
    ciclo = repete = False
    if n >= 6 and len(E.infl) and np.isfinite(W).all():
        X = W[..., :3, 3][:, E.infl] / medir.altura(E, medir.corpo(E)) * 100      # ossos e coluna 3 no mesmo índice trocariam os eixos
        ciclo, repete = medir._fecha(X, md.entre(R[0], R[-1])[E.infl])
        if repete:
            W, R = np.concatenate([W, W[:1]]), np.concatenate([R, R[:1]])
    X = W[..., :3, 3]
    mundo = rig.bases < 0
    G = np.tile(np.eye(3), (len(W), len(rig.bases), 1, 1))
    G[:, ~mundo] = orto(W[:, rig.bases[~mundo], :3, :3] @ np.swapaxes(E.bind[rig.bases[~mundo], :3, :3], -1, -2))
    origem = np.where((rig.raiz < 0)[None, :, None], 0., X[:, rig.raiz])
    comp = np.where(rig.comp >= .03, rig.comp, np.nan)                              # o corte de medidas._cadeias: menor que 3 cm não serve de unidade
    D = np.einsum('npji,npj->npi', G[:, rig.qual], X[:, rig.ponta] - origem) / comp[None, :, None]
    v, a = medir.derivadas(D, fps, ciclo, 2)[1:3] if n >= 3 else (np.full_like(D, np.nan),) * 2
    tor = np.full((len(W), len(rig.torce)), np.nan)
    if rig.torce:
        o, eixo = [x[1] for x in rig.torce], np.array([x[2] for x in rig.torce])
        q = md._qmul(np.broadcast_to(R[:1, o] * [-1, -1, -1, 1], R[:, o].shape), R[:, o])
        tor = np.degrees(np.unwrap(2 * np.arctan2((q[..., :3] * eixo).sum(-1), q[..., 3]), axis=0))
    t = rig.trechos
    comprimento = rig._soma(np.linalg.norm(X[:, t[:, 1]] - X[:, t[:, 2]], axis=-1)) / np.where(rig.repouso > 1e-3, rig.repouso, np.nan)
    escala = np.cbrt(np.abs(np.linalg.det(W[:, rig.ponta, :3, :3]) / np.linalg.det(E.bind[rig.ponta, :3, :3])))
    return dict(D=D, v=v, a=a, torcao=tor, comprimento=comprimento, escala=escala, G=G, X=X, R=R, ciclo=bool(ciclo), repete=bool(repete))


def _resumir(rig, pose, fps):
    """-> (matriz peças x COLUNAS, ciclo)"""
    P = len(rig.pecas)
    A = np.full((P, len(COLUNAS)), np.nan)
    c = {k: i for i, k in enumerate(COLUNAS)}
    trilha = np.array([pose['trilha'][x].any() for x in rig.caminhos], bool)
    if len(pose['W']) < 3 or not P:
        A[:, 0] = np.where(trilha, ESTADOS.index('curta'), ESTADOS.index('sem_trilha'))
        return A, False
    s = _sinais(rig, pose, fps)
    n, vel = len(s['D']), np.linalg.norm(s['v'], axis=-1)
    A[:, c['amplitude']] = np.linalg.norm(np.ptp(s['D'], axis=0), axis=-1)
    A[:, c['vel95']], A[:, c['acel95']] = np.percentile(vel, 95, 0), np.percentile(np.linalg.norm(s['a'], axis=-1), 95, 0)
    k, o = np.array(rig.membros, int).T
    unicos, onde = np.unique(o, return_inverse=True)
    giro = _maior_giro(s['R'][:, unicos])
    A[:, c['giro']] = -np.inf
    np.maximum.at(A[:, c['giro']], k, giro[onde])
    if rig.torce:
        x = np.full(P, -np.inf)
        np.maximum.at(x, [t[0] for t in rig.torce], np.ptp(s['torcao'], axis=0))
        A[:, c['torcao']] = np.where(np.isfinite(x), x, np.nan)
    A[:, c['comp_min']], A[:, c['comp_max']] = s['comprimento'].min(0), s['comprimento'].max(0)
    ok = np.isfinite(vel).all(0) & (np.nan_to_num(vel).max(0) > 1e-4)
    topo = np.nan_to_num(vel).argmax(0)
    ultimo = n - 1 - (np.nan_to_num(vel) > .15 * np.nan_to_num(vel).max(0))[::-1].argmax(0)
    A[ok, c['pico']] = topo[ok] / (n - 1)
    if not s['ciclo']:
        assenta = ok & (ultimo < n - 1)
        A[assenta, c['recupera_ms']] = (ultimo - topo)[assenta] * 1000 / fps
    # Quanto a base arrasta a peça contra o movimento próprio da ponta, como em medidas._cadeias.
    wb = np.linalg.norm(md._giro(quat(s['G'])), axis=-1)[:, rig.qual] * fps * rig.comp + np.linalg.norm(np.diff(s['X'][:, rig.raiz], axis=0), axis=-1) * fps
    A[:, c['atraso_ms']], A[:, c['atraso_corr']] = _defasas(np.where(~ok | (rig.base < 0), np.nan, wb), np.linalg.norm(np.diff(s['D'], axis=0), axis=-1) * fps, fps)
    finita = np.isfinite(s['X'][:, rig.ponta]).all((0, 2))
    parada = (np.nan_to_num(A[:, c['amplitude']]) < .002) & (A[:, c['giro']] < .5)
    estado = np.where(parada, ESTADOS.index('imovel'), ESTADOS.index('medida'))
    estado = np.where((s['escala'].max(0) < .01) | (np.nan_to_num(s['comprimento'].max(0), nan=1.) < 1e-3), ESTADOS.index('encolhida'), estado)
    estado = np.where(finita, estado, ESTADOS.index('nao_finita'))
    estado = np.where(trilha, estado, ESTADOS.index('sem_trilha'))
    A[:, 0] = estado
    A[estado > ESTADOS.index('imovel'), 1:] = np.nan
    return A, s['ciclo']


def _arquivo(p):
    return next((x for x in (p.with_suffix('.py'), p / '__init__.py') if x.is_file()), None)


def _importa(p, x):
    """{nome: (arquivo, símbolo)} de um `from .a import b`. Símbolo vazio: o nome é o próprio módulo."""
    onde, r = p.parents[x.level - 1].joinpath(*(x.module or '').split('.')), {}
    for y in x.names:
        sub = _arquivo(onde / y.name)
        r[y.asname or y.name] = (sub, None) if sub else (_arquivo(onde), y.name)
    return r


@lru_cache(None)
def _modulo(p):
    """({nome global: [nós que o definem]}, importados) de um arquivo da ferramenta."""
    nomes, de_fora = {}, {}
    for x in ast.parse(p.read_text()).body:
        if isinstance(x, ast.ImportFrom) and x.level:
            de_fora.update(_importa(p, x))
        elif isinstance(x, (ast.FunctionDef, ast.ClassDef)):
            nomes.setdefault(x.name, []).append(x)
        elif isinstance(x, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for y in x.targets if isinstance(x, ast.Assign) else [x.target]:
                for z in ast.walk(y):
                    if isinstance(z, ast.Name):
                        nomes.setdefault(z.id, []).append(x)
    return nomes, de_fora


@lru_cache(None)
def _ler_codigo(p, nome):
    """-> (assinatura do código, [(arquivo, símbolo) que ele cita])"""
    nomes, de_fora = _modulo(p)
    if nome not in nomes:
        return '', [de_fora[nome]] if de_fora.get(nome, (0, 0))[1] else []
    r, cita = [], set()
    for x in nomes[nome]:
        L = list(ast.walk(x))
        for y in L:
            if isinstance(y, ast.ImportFrom) and y.level:
                de_fora = de_fora | _importa(p, y)
            elif isinstance(y, (ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(y, False) is not None:
                y.body = y.body[1:] or [ast.Pass()]
        for y in L:
            if isinstance(y, ast.Name):
                cita.add((p, y.id) if y.id not in de_fora else de_fora[y.id])
            elif isinstance(y, ast.Attribute) and isinstance(y.value, ast.Name) and y.value.id in de_fora and de_fora[y.value.id][1] is None:
                cita.add((de_fora[y.value.id][0], y.attr))
        r.append(ast.dump(x))
    return hashlib.blake2b(''.join(r).encode()).hexdigest(), [x for x in cita if x[0] and x[1]]


def _alcance(*raizes):
    """Assinatura de todo o código da ferramenta que as raízes alcançam: funções, classes e constantes, em qualquer módulo, mais o núcleo compilado.
    Lida do fonte: não depende do que já rodou nem da pasta. Comentário, espaço e docstring não contam."""
    aqui = Path(__file__).resolve()
    vistos, fila = {}, [(aqui, x) for x in raizes]
    while fila:
        x = fila.pop()
        if x not in vistos:
            vistos[x], cita = _ler_codigo(*x)
            fila += cita
    h = hashlib.blake2b(digest_size=5)
    for (p, nome), codigo in sorted(vistos.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        if codigo:
            h.update(f'{p.relative_to(aqui.parent)}:{nome}:{codigo}'.encode())
    for p in sorted(aqui.parent.glob('forja_nucleo*')):
        h.update(p.read_bytes())
    return h.hexdigest()


# ------------------------------------------------------------------ malha: que submalha mostra cada peça
def _submalhas(skn, rig):
    """{peça: [submalhas em que ela tem peso]}"""
    m, E = fm.ler_skn(skn), rig.E
    O = E.infl[np.minimum(m['v']['b'].astype(int), len(E.infl) - 1)]
    pesa = np.zeros((len(m['subs']), len(E)), bool)
    for k, (_, v0, nv, *_) in enumerate(m['subs']):
        o, w = O[v0:v0 + nv], m['v']['w'][v0:v0 + nv]
        pesa[k, np.unique(o[w > 1e-4])] = True
    return {p['nome']: [m['subs'][k][0] for k in np.flatnonzero(pesa[:, p['ossos']].any(1))] for p in rig.pecas}


def _escondidas(w, slot):
    """(hashes que a skin esconde ao nascer, tem formas por nível?)"""
    for e in fm.Bin(w.ler(f"data/characters/{slot['ch']}/skins/skin{slot['skin']}.bin")).entradas:
        m = fm.campo(e, 'skinMeshProperties')
        if m is not None:
            nomes = re.split(r'[,\s]+', fm.valor(m, 'initialSubmeshToHide') or '')
            u = fm.campo(e, 'SkinUpgradeData')
            return {fm.H(x) for x in nomes if x}, bool(u is not None and fm.valor(u, 'mGearSkinUpgrades'))
    return set(), False


def _visivel(subs, some, eventos, n):
    """Quadros (n,) em que alguma submalha da peça aparece. A regra é a de base.ver._vis: mostrar vence esconder. None sem submalha."""
    if not subs:
        return None
    r = np.zeros(n, bool)
    ev = [e for e in eventos if e['tipo'] == 'SubmeshVisibility']
    for s in subs:
        h = fm.H(s)
        e, m = np.full(n, h in some), np.zeros(n, bool)
        for x in ev:
            a, b = max(0, int(np.ceil(x['inicio']))), n if x['fim'] is None else int(x['fim']) + 1
            for campo, alvo in (('mHideSubmeshList', e), ('mShowSubmeshList', m)):
                if any(_hash(y) == h if isinstance(y, str) else y == h for y in x.get(campo, [])):
                    alvo[a:b] = True
        r |= m | ~e
    return r


# ------------------------------------------------------------------ índice
def preparar(db):
    """Cria as tabelas próprias em `idx`. Não toca nas de outros domínios."""
    for t in TABELAS:
        db.execute('CREATE TABLE IF NOT EXISTS idx.' + t)


def _guardado(db, tabela, chave, fonte):
    k = ' AND '.join(f'{x}=?' for x in chave)
    r = db.execute(f'SELECT * FROM idx.{tabela} WHERE {k}', tuple(chave.values())).fetchone()
    return r if r is not None and (fonte is None or r['fonte'] == fonte) and ('versao' not in r.keys() or r['versao'] == (MEDIDA if tabela == 'mov_medidas' else VERSAO)) else None


def _rig_id(db, nome, skl, gravar=True):
    """Conteúdo do SKL. O mesmo esqueleto aparece em vários caminhos."""
    w, fonte = _abrir(nome)
    r = _guardado(db, 'mov_rigs', dict(wad=nome, skl=skl), fonte if w else None)
    if r:
        return r['rig']
    if w is None or int(skl, 16) not in w.blocos:
        return None
    rig = _conteudo(w.ler(int(skl, 16)))
    if gravar:
        db.execute('INSERT OR REPLACE INTO idx.mov_rigs VALUES(?,?,?,?)', (nome, skl, fonte, rig))
    return rig


def _da_base(db, conteudos, rig, slot, ritmos, gravar=True):
    """{conteudo: (origem, linha de medidas)}. propria: medida neste slot. mesmo_rig: em outro slot de SKL idêntico. outro_ritmo, outro_rig: herdadas, só indicam."""
    r = {}
    for k in conteudos:
        x = db.execute('SELECT m.conteudo, m.ch, m.skin, m.skl, m.fps, m.n, m.ciclo, m.aditivo, k.wad FROM medidas m LEFT JOIN campeoes k ON k.ch=m.ch WHERE m.conteudo=?', (k,)).fetchone()
        if x is None:
            r[k] = 'ausente', None
        elif not x['skl'] or not x['wad'] or (outro := _rig_id(db, x['wad'], x['skl'], gravar)) is None:
            r[k] = 'rig_desconhecido', x
        elif outro != rig:
            r[k] = 'outro_rig', x
        elif all(abs(x['fps'] - f) > .1 for f in ritmos[k]):
            r[k] = 'outro_ritmo', x
        else:
            r[k] = 'propria' if (x['ch'], x['skin']) == (slot['ch'], slot['skin']) else 'mesmo_rig', x
    return r


def _tem_curva(conteudos):
    """Conteúdos com curva na versão atual, ou None quando o arquivo de curvas não existe aqui."""
    if not sinais.ARQ.is_file():
        return None
    with closing(sinais._abrir()) as c:
        return {k for k in conteudos if c.execute('SELECT 1 FROM curvas WHERE conteudo=? AND versao=?', (k, sinais.VERSAO)).fetchone()}


def _clipes(db, slot):
    return [dict(x) for x in db.execute('''SELECT c.*, a.conteudo, a.legivel, t.modo, t.peso peso_trilha FROM clipes c LEFT JOIN anms a ON a.anm=c.anm
        LEFT JOIN trilhas t ON t.grafo=c.grafo AND t.trilha=c.trilha WHERE c.grafo=? ORDER BY c.clipe''', (slot['grafo'],))]


def _ritmo(x):
    """Quadros por segundo no jogo: um a cada mTickDuration, 30 se o grafo não diz (base/MOTOR.md)"""
    return round(1 / x['tique'], 3) if x['tique'] else 30.


def _chave(x):
    return x['conteudo'], round(_ritmo(x) * 1000)


def _censo(L):
    transicao = ('entra_', 'sai_')
    return dict(total=len(L), atomicos=sum(bool(x['anm']) for x in L), tipos=dict(Counter(x['tipo'] for x in L)), nao_reconhecidos=sum(x['categoria'] == 'outro' for x in L),
                sem_nome=sum(bool(re.fullmatch('[0-9a-f]{8}', x['clipe'])) for x in L), de_transicao=sum(x['categoria'].startswith(transicao) for x in L),
                trilha_aditiva=sum(bool(x['modo']) for x in L), mascarados=sum(bool(x['mascara']) for x in L))


def _estado_do_slot(slot):
    return 'sem_grafo' if not slot['grafo'] else 'sem_rig' if not slot['skl'] else None


def _wad_de(db, slot):
    r = db.execute('SELECT wad FROM campeoes WHERE ch=?', (slot['ch'],)).fetchone()
    return r['wad'] if r else slot['ch']


def _fonte_base(db):
    """Base e curvas: patch, tamanho e hora. Contar linhas não vê uma base refeita com o mesmo número delas."""
    p = [Path(x[2]) for x in db.execute('PRAGMA database_list') if x[1] == 'main' and x[2]] + [sinais.ARQ]
    return [x[0] for x in db.execute("SELECT valor FROM meta WHERE chave='patch'")] + [[x.stat().st_size, x.stat().st_mtime_ns] if x.is_file() else None for x in p]


def indexar(db, slot):
    """Mede o que falta e devolve as contagens do slot. Quem chama abre e fecha a transação. Repetir sem mudança de fonte só relê o resultado."""
    slot = dict(slot)
    ident = f"{slot['ch']}/{slot['skin']}"
    nome = _wad_de(db, slot)
    w, fonte = _abrir(nome)
    assinatura = _conteudo(json.dumps([VERSAO, MEDIDA, _fonte_base(db), _fonte_nomes(), fonte, *(slot[k] for k in ('grafo', 'skl', 'skn'))]).encode())
    pronto = db.execute('SELECT assinatura, estado, dados FROM idx.mov_slots WHERE ch=? AND skin=?', (slot['ch'], slot['skin'])).fetchone()
    if pronto and pronto['assinatura'] == assinatura and pronto['estado'] not in ('falha', 'sem_wad', 'parcial'):      # o que faltou é tentado de novo
        return json.loads(pronto['dados']) | dict(reaproveitado=True)
    L = _clipes(db, slot) if slot['grafo'] else []
    r = dict(id=ident, versao=VERSAO, estado=_estado_do_slot(slot), clipes=_censo(L), lacunas={})
    if r['estado'] is None and w is None:
        r.update(estado='sem_wad', motivo=fonte)
    if r['estado'] is None:
        try:
            _indexar(db, slot, nome, w, fonte, L, r)
        except FALHAS as e:
            r.update(estado='falha', motivo=f'{type(e).__name__}: {str(e)[:120]}')
    db.execute('INSERT OR REPLACE INTO idx.mov_slots VALUES(?,?,?,?,?)', (slot['ch'], slot['skin'], assinatura, r['estado'], json.dumps(r, ensure_ascii=False, separators=(',', ':'))))
    return r | dict(reaproveitado=False)


def _indexar(db, slot, nome, w, fonte, L, r):
    rig_id = _rig_id(db, nome, slot['skl'])
    if rig_id is None:
        r.update(estado='sem_rig', motivo='SKL fora do WAD local')
        return
    # peças: só monta o esqueleto se for medir ou se o rig é novo
    x = _guardado(db, 'mov_pecas', dict(rig=rig_id), None)
    if x:
        ficha = _abrir_pacote(x['dados'])
    else:
        R = _modelo(nome, slot['skl'])
        ficha = dict(ossos=len(R.E), com_peso=len(set(R.E.infl)), em_peca=len(set(R.E.infl) & {i for p in R.pecas for i in p['ossos']}), faltam=R.faltam, pecas=R.pecas)
        db.execute('INSERT OR REPLACE INTO idx.mov_pecas VALUES(?,?,?)', (rig_id, VERSAO, _pacote(ficha)))
    pecas = ficha['pecas']
    x = _guardado(db, 'mov_grafos', dict(grafo=slot['grafo']), _fonte_grafo(fonte))
    grafo = _abrir_pacote(x['dados']) if x else _ler_grafo(db, w, slot['grafo'])
    if not x:
        db.execute('INSERT OR REPLACE INTO idx.mov_grafos VALUES(?,?,?,?)', (slot['grafo'], _fonte_grafo(fonte), VERSAO, _pacote(grafo)))
    subs = None
    if slot['skn'] and int(slot['skn'], 16) in w.blocos:
        x = _guardado(db, 'mov_malhas', dict(wad=nome, skn=slot['skn'], rig=rig_id), fonte)
        subs = _abrir_pacote(x['dados']) if x else _submalhas(w.ler(int(slot['skn'], 16)), _modelo(nome, slot['skl']))
        if not x:
            db.execute('INSERT OR REPLACE INTO idx.mov_malhas VALUES(?,?,?,?,?,?)', (nome, slot['skn'], rig_id, fonte, VERSAO, _pacote(subs)))
    # animações: uma medida por conteúdo, rig e ritmo
    tocam = [x for x in L if x['anm']]
    alvos, chaves_anm = {}, {x['anm'] for x in tocam}
    for x in tocam:
        alvos.setdefault(_chave(x), x['anm'])
    boas, novas, erros = {}, 0, Counter()
    lidos = {}
    for (k, ritmo), anm in sorted(alvos.items(), key=lambda x: str(x[0])):
        x = k and _guardado(db, 'mov_medidas', dict(conteudo=k, rig=rig_id, ritmo=ritmo), None)
        if not x:
            x, erro = _medir(db, w, nome, slot['skl'], rig_id, k, anm, ritmo, lidos)
            if erro:
                erros[erro] += 1
                continue
            novas += 1
        boas[k, ritmo] = x
    acessiveis = sum(int(a, 16) in w.blocos for a in chaves_anm)
    ritmos = {}
    for k, q in alvos:
        ritmos.setdefault(k, []).append(q / 1000)
    base = _da_base(db, ritmos, rig_id, slot, ritmos)
    curvas = _tem_curva(ritmos)
    vale = {k for k, (o, _) in base.items() if o in ('propria', 'mesmo_rig')}
    series = {k: {y[0] for y in db.execute('SELECT cadeia FROM cadeias WHERE conteudo=?', (k,))} for k in vale}
    # pares peça-ação: cada clipe que toca um ANM contra cada peça do rig
    some, formas = _escondidas(w, slot)
    pais = _dos_pais(L, grafo)
    pares, com_cadeia, soltas = Counter(), 0, sum(p['metodo'] != 'corpo' for p in pecas)
    distintos = Counter()
    contados = set()
    for x in tocam:
        m = boas.get(_chave(x))
        if m is None:
            pares['sem_animacao'] += len(pecas)
            continue
        estados = _matriz(m)[:, 0].astype(int)
        ev = _eventos(grafo, pais, x['clipe'])
        for p, e in zip(pecas, estados):
            v = _visivel(subs.get(p['nome']), some, ev, m['quadros']) if subs else None
            pares['oculta' if v is not None and not v.any() and ESTADOS[e] in ('medida', 'imovel') else ESTADOS[e]] += 1
            com_cadeia += p['nome'] in series.get(x['conteudo'], ())
        if _chave(x) not in contados:
            contados.add(_chave(x))
            distintos.update(ESTADOS[e] for e in estados)
    r.update(estado='completo' if len(boas) == len(alvos) else 'parcial', rig=rig_id, transicoes=grafo['misturas'], eventos=dict(Counter(e['tipo'] for v in grafo['eventos'].values() for e in v)),
             animacoes=dict(chaves_anm=len(chaves_anm), acessiveis=acessiveis, conteudos=len(ritmos), por_ritmo=len(alvos), medidas=len(boas), novas=novas, reusadas=len(boas) - novas,
                            aditivas=sum(bool(x['aditivo']) for x in boas.values()), ciclos=sum(bool(x['ciclo']) for x in boas.values()), quadros=sum(x['quadros'] for x in boas.values())),
             base=dict(medidas=dict(Counter(o for o, _ in base.values())), curvas=None if curvas is None else sum(k in curvas and k in vale for k in ritmos), curvas_herdadas=None if curvas is None else sum(k in curvas and k not in vale for k in ritmos)),
             pecas=dict(total=len(pecas), tipos=dict(Counter(p['tipo'] for p in pecas)), ossos_com_peso=ficha['com_peso'], em_peca=ficha['em_peca'], sem_malha=None if subs is None else sum(not subs[p['nome']] for p in pecas)),
             pares=dict(total=len(tocam) * len(pecas), **pares), pares_distintos=dict(total=len(boas) * len(pecas), **distintos), pares_soltos=dict(total=len(tocam) * soltas, com_cadeia_da_base=com_cadeia))
    faltam = {
        'partes do corpo sem osso reconhecido': ficha['faltam'], 'animações com falha': dict(erros), 'ANM fora do WAD': len(chaves_anm) - acessiveis,
        'clipes do catálogo ausentes no BIN': len({f"{_hash(x['clipe']):08x}" for x in L} - set(grafo['clipes'])), 'clipes do BIN ausentes no catálogo': len(set(grafo['clipes']) - {f"{_hash(x['clipe']):08x}" for x in L}),
        'malha ausente, visibilidade desconhecida': int(subs is None), 'formas por nível não aplicadas à visibilidade': int(formas),
        'ossos com peso fora das peças, acessíveis por osso': ficha['com_peso'] - ficha['em_peca']}
    r['lacunas'] = {k: v for k, v in faltam.items() if v}


def _medir(db, w, nome, skl, rig_id, k, anm, ritmo, lidos):
    linha = dict(conteudo=k, rig=rig_id, ritmo=ritmo, versao=MEDIDA, quadros=None, ciclo=None, aditivo=None, dados=None)
    try:
        if anm not in lidos:                                                       # o mesmo ANM em outro ritmo aproveita a pose
            lidos.clear()
            d = w.ler(int(anm, 16))
            if _conteudo(d) != k:
                raise ValueError('conteúdo difere do catálogo')
            lidos[anm] = _pose(d, _modelo(nome, skl).E)
        p = lidos[anm]
        with np.errstate(all='ignore'):
            A, ciclo = _resumir(_modelo(nome, skl), p, ritmo / 1000)
            dados = zlib.compress(A.astype('<f2').T.tobytes(), 9)                  # acima de 65504 vira infinito: fora da escala, não um teto
        linha.update(quadros=len(p['W']), ciclo=int(ciclo), aditivo=int(p['aditivo']), dados=dados)
    except FALHAS as e:
        # Falha não é gravada por conteúdo: o mesmo arquivo pode existir em outro WAD. Fica nas lacunas do slot.
        return None, 'fora do WAD local' if isinstance(e, KeyError) else f'{type(e).__name__}: {str(e)[:80]}'
    db.execute('INSERT OR REPLACE INTO idx.mov_medidas VALUES(?,?,?,?,?,?,?,?)', tuple(linha.values()))
    return linha, None


def _matriz(m):
    return np.frombuffer(zlib.decompress(m['dados']), '<f2').reshape(len(COLUNAS), -1).T.astype(float)


# ------------------------------------------------------------------ consulta
def _limpo(x, casas=5):
    if isinstance(x, dict):
        return {k: _limpo(v, casas) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpo(v, casas) for v in x]
    if isinstance(x, np.ndarray):
        return _limpo(x.tolist(), casas)
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), casas) if np.isfinite(x) else None
    return int(x) if isinstance(x, np.integer) else x


def _metricas(linha):
    r = dict(estado=ESTADOS[int(linha[0])], **{k: None if not np.isfinite(v) else float(f'{v:.4g}') for k, v in zip(COLUNAS[1:], linha[1:])})
    fora = [k for k, v in zip(COLUNAS, linha) if np.isinf(v)]
    return r | dict(fora_da_escala=fora) if fora else r


def _parecidos(n, L):
    baixo = {x.lower(): x for x in L}
    p = n.lower()
    r = [x for x in L if x.lower().startswith(p)] + [baixo[x] for x in difflib.get_close_matches(p, baixo, 8, .6)]
    return list(dict.fromkeys(r))[:12]


def _achar(L, pedido):
    """-> (clipes, como achou). Só aceita o nome pedido, a mesma grafia sem sublinhado, ou o hash de um ANM ou conteúdo."""
    p = pedido.lower()
    for como, casa in (('nome', lambda x: x['clipe'].lower() == p), ('anm', lambda x: p in (x['anm'], x['conteudo'])),
                       ('grafia sem sublinhado', lambda x: x['clipe'].lower().replace('_', '') == p.replace('_', ''))):
        r = [x for x in L if casa(x)]
        if r and (como != 'grafia sem sublinhado' or len(r) == 1):
            return r, como
    return [], None


def _folhas(por, x, caminho=()):
    """[(clipe que toca ANM, caminho desde o pedido)] e os filhos que o grafo cita e não tem. Todas as variantes, sem escolher uma."""
    if x['anm']:
        return [(x, list(caminho))], []
    r, faltam = [], []
    filhos, pares = json.loads(x['filhos'] or '[]'), json.loads(x['pares'] or '[]')
    valores = {n: v for v, n in pares}
    for i, n in enumerate(dict.fromkeys(filhos + [n for _, n in pares])):
        y = por.get(n.lower())
        if y is None:
            faltam.append(n)
        elif len(caminho) < 8 and all(n != c['clipe'] for c in caminho):
            passo = dict(de=x['clipe'], tipo=x['tipo'], clipe=n)
            if n in valores:
                passo['valor'] = bool(valores[n]) if x['tipo'] == 'ConditionBool' else valores[n]
            elif x['tipo'] in ('Sequencer', 'ConditionBool'):
                passo['ordem'] = i
            a, b = _folhas(por, y, (*caminho, passo))
            r += a
            faltam += b
    unicas = {}
    for y, c in r:
        unicas.setdefault(y['clipe'], (y, c))
    return list(unicas.values()), list(dict.fromkeys(faltam))


def _dos_pais(L, grafo):
    """{clipe em minúsculas: [eventos dos clipes que o chamam]}: a Riot põe no pai o que vale nos filhos (grafo.eventos_dos_pais)."""
    por, r = {x['clipe'].lower(): x for x in L}, {}
    for x in L:
        ev = grafo['eventos'].get(f"{_hash(x['clipe']):08x}", []) if not x['anm'] else []
        for y, _ in _folhas(por, x)[0] if ev else ():
            r.setdefault(y['clipe'].lower(), []).extend(dict(e, de=x['clipe']) for e in ev)
    return r


def _eventos(grafo, pais, clipe):
    """Os do clipe e os de quem o chama. O mesmo clipe tocado por fora do pai não teria os dele."""
    return grafo['eventos'].get(f'{_hash(clipe):08x}', []) + pais.get(clipe.lower(), [])


CORPO = dict(braco='braco', bracos='braco', antebraco='braco', mao='mao', maos='mao', perna='perna', pernas='perna', pe='pe', pes='pe', cabeca='cabeca', coluna='coluna', tronco='coluna', peito='coluna',
             quadril='quadril', bacia='quadril', pelve='quadril', arma='arma', armas='arma')


def _filtrar(pecas, componente, lado):
    """Índices das peças pedidas e a leitura que se fez do pedido."""
    leitura = {}
    if componente:
        t = normal(componente).replace('_', ' ')
        m = re.search(r'\b(esquerd|direit)[oa]s?\b', t)
        if m:
            lado = lado or m[1] + 'o'
            t = re.sub(r'\s*\b(esquerd|direit)[oa]s?\b\s*', ' ', t).strip()
        exata = [i for i, p in enumerate(pecas) if p['nome'].lower() == componente.lower()]
        faceta = ALIAS.get(t, t)
        r = exata or [i for i, p in enumerate(pecas) if p['tipo'] == CORPO.get(t)]
        leitura['componente'] = 'nome da peça' if exata else 'tipo'
        if not r and t in CORPO:
            leitura['aviso'] = f'o rig não tem {CORPO[t]} reconhecido. As peças abaixo só têm o nome parecido'
        if not r:
            r = [i for i, p in enumerate(pecas) if p['tipo'] == faceta or p['metodo'] != 'corpo' and faceta in _nominais(p['nome'])]
            leitura['componente'] = f'faceta {faceta}'
        if not r and len(t) >= 3:
            r = [i for i, p in enumerate(pecas) if t.replace(' ', '_') in p['nome'].lower()]
            leitura['componente'] = 'trecho do nome do osso'
    else:
        r = list(range(len(pecas)))
    if lado:
        r = [i for i in r if pecas[i]['lado'] == lado]
        leitura['lado'] = lado
    return r, leitura, lado


class _Contexto:
    """Tudo o que uma consulta abre, uma vez, e só se precisar."""

    def __init__(self, db, slot):
        self.db, self.slot = db, slot
        self.nome = _wad_de(db, slot)
        self.w, self.fonte = _abrir(self.nome)
        self.rig_id = _rig_id(db, self.nome, slot['skl'], gravar=False)
        self.rig = _modelo(self.nome, slot['skl']) if self.w and self.rig_id else None
        x = _guardado(db, 'mov_pecas', dict(rig=self.rig_id), None) if self.rig is None else None
        self.pecas = self.rig.pecas if self.rig else _abrir_pacote(x['dados'])['pecas'] if x else []
        self.faltam = self.rig.faltam if self.rig else _abrir_pacote(x['dados'])['faltam'] if x else []
        self.L = _clipes(db, slot)
        x = _guardado(db, 'mov_grafos', dict(grafo=slot['grafo']), _fonte_grafo(self.fonte) if self.w else None)
        self.grafo = _abrir_pacote(x['dados']) if x else _ler_grafo(db, self.w, slot['grafo']) if self.w else dict(bin=None, clipes=[], misturas=None, eventos={})
        self.pais = _dos_pais(self.L, self.grafo)
        self.some, self.formas = _escondidas(self.w, slot) if self.w else (set(), False)
        self.subs, self._corpo = None, None
        if self.rig and slot['skn'] and int(slot['skn'], 16) in self.w.blocos:
            x = _guardado(db, 'mov_malhas', dict(wad=self.nome, skn=slot['skn'], rig=self.rig_id), self.fonte)
            self.subs = _abrir_pacote(x['dados']) if x else _submalhas(self.w.ler(int(slot['skn'], 16)), self.rig)

    def eventos(self, clipe):
        return _eventos(self.grafo, self.pais, clipe)

    def medida(self, x):
        k, ritmo = _chave(x)
        return _guardado(self.db, 'mov_medidas', dict(conteudo=k, rig=self.rig_id, ritmo=ritmo), None)

    def corpo(self):
        """O modelo de extrair.abrir_modelo, com a régua do campeão lida desta conexão."""
        if self._corpo is None:
            E = self.rig.E
            C = medir.corpo(E)
            massa, escala = ex._malha(self.w, self.slot['ch'], self.slot['skin'], E, self.slot['skn'])
            regua = None
            r = self.db.execute('SELECT s.skl, s.skn, k.locomocao FROM skins s JOIN campeoes k ON k.ch=s.ch WHERE s.ch=? AND s.skin=0', (self.slot['ch'],)).fetchone()
            try:
                Z = Esqueleto(self.w.ler(int(r['skl'], 16)))
                regua = medir.regua(Z, medir.corpo(Z), ex._malha(self.w, self.slot['ch'], 0, Z, r['skn'])[0], r['locomocao'] == 'dois pés')
            except FALHAS:
                pass
            self._corpo = dict(E=E, C=C, massa=massa, escala=escala, alt=medir.altura(E, C, massa, regua))
        return self._corpo


def _apoios(ctx, x, pose, fase):
    """Os apoios medidos pela mesma conta da consulta local (corrida._fases). -> ([quadros de cada apoio], detector ou motivo)"""
    if x['categoria'] not in medir.MARCHAS:
        return [], f"apoio exige locomoção, este clipe é {x['categoria']}"
    if pose['aditivo'] or x['modo'] or x['mascara']:
        return [], 'clipe aditivo ou mascarado, falta composição'
    m, fps = ctx.corpo(), _ritmo(x)
    with np.errstate(all='ignore'):
        valores = medir.clipe(m['E'], pose['W'], pose['R'], fps, x['categoria'], m['C'], m['alt'], m['massa'], unidade=100 * m['escala'])[0]
        f = corrida._fases(m, dict(W=pose['W'], fps=fps), valores)
    if not f:
        return [], 'sem contato confiável: os pés não fecham o ciclo ou não há esteira'
    return [a['frames'] for a in f['apoios'] if fase == 'apoio_' + a['pe']], f['origem']


def _recortar(g, inicio, fim):
    a, b = (int(np.floor(x * (len(g) - 1) + .5)) for x in (inicio, fim))
    return g[a:b + 1]


def _trs(E, pose, ossos, f):
    """local: o que o arquivo guarda, unidades do jogo. mundo: metros, Z para cima, frente em -Y, esquerda em +X."""
    r = {}
    for i in ossos:
        M = pose['W'][f, i]
        r[E.nomes[i]] = dict(com_trilha=bool(pose['trilha'][i]),
                             local=dict(t=_limpo(pose['T'][f, i], 4), r=_limpo(pose['R'][f, i], 6), s=_limpo(pose['S'][f, i], 5)),
                             mundo=dict(t=_limpo(M[:, :3, 3]), r=_limpo(quat(orto(M[:, :3, :3])), 6), s=_limpo(np.linalg.norm(M[:, :3, :3], axis=1))))
    return r


def _aparicao(rig, k, pose, v, f=slice(None)):
    """-> (fração visível nos quadros f ou None, de onde ela sai). Exige as duas coisas: submalha ligada no grafo (v, None = desconhecida) e escala.
    escala_zero: todos os ossos com peso abaixo de 1 % do repouso, o corte de `encolhida`. incerto: pose inválida, peça achatada ou recolhida a um
    ponto com escala viva, ou aditivo, cuja escala vem do clipe de baixo."""
    E, com_peso = rig.E, set(rig.E.infl)
    o = [i for i in rig.pecas[k]['ossos'] if i in com_peso] or rig.pecas[k]['ossos']
    M, B = pose['W'][f][:, o], E.bind[o]
    with np.errstate(all='ignore'):
        eixo = np.linalg.norm(M[..., :3, :3], axis=-2).max(-1) / np.linalg.norm(B[:, :3, :3], axis=-2).max(-1)
        volume = np.cbrt(np.abs(np.linalg.det(M[..., :3, :3]) / np.linalg.det(B[:, :3, :3])))
        trecho, repouso = (np.linalg.norm(np.diff(x[..., :3, 3], axis=-2), axis=-1).sum(-1) for x in (M, B))
        morto = eixo < .01
        zero = morto.all(1)
        duvida = ~np.isfinite(M).all((1, 2, 3)) | ~zero & ((volume < .01).all(1) | (repouso > 1e-3) & (trecho < 1e-3 * repouso)) | pose['aditivo']
    if v is None:
        visivel = 0. if zero.all() and not duvida.any() else None
    else:
        v = v[f]
        visivel = None if (v & duvida).any() else round(float((v & ~zero).mean()), 4)
    return visivel, dict(grafo=None if v is None else round(float(v.mean()), 4), escala_zero=round(float(zero.mean()), 4), escala_zero_em_parte=round(float((morto.any(1) & ~zero).mean()), 4),
                         incerto=round(float(duvida.mean()), 4))


def _serie(rig, k, pose, s, f, fps):
    """Uma peça nos quadros f. Velocidade e aceleração saem do clipe inteiro: o recorte não cria borda."""
    p, t = rig.pecas[k], [i for i, x in enumerate(rig.torce) if x[0] == k]
    v, a = s['v'][f, k], s['a'][f, k]
    r = dict(quadros=list(f), ms=_limpo(np.asarray(f) * 1000 / fps, 2), relativo=_limpo(s['D'][f, k]), velocidade=_limpo(v, 4), aceleracao=_limpo(a, 3),
             comprimento=_limpo(s['comprimento'][f, k], 4), torcao_graus={rig.E.nomes[rig.torce[i][1]]: _limpo(s['torcao'][f, i], 3) for i in t})
    # Um quadro é uma pose: a excursão dela é desconhecida, não zero.
    r['resumo'] = _limpo(dict(amplitude=np.linalg.norm(np.ptp(s['D'][f, k], axis=0)) if len(f) > 1 else None, velocidade_max=np.linalg.norm(v, axis=1).max(), aceleracao_max=np.linalg.norm(a, axis=1).max(),
                              comp_min=s['comprimento'][f, k].min(), comp_max=s['comprimento'][f, k].max()))
    if len(f) * len(p['ossos']) <= MAX_TRS:
        r['ossos'] = _trs(rig.E, pose, p['ossos'], f)
    else:
        r['ossos'] = f'{len(f)} quadros de {len(p["ossos"])} ossos: peça um osso ou um intervalo menor'
    return r


def _vinculos(ctx, pose, lado, f, eventos):
    """O que está ligado à mão: ossos, arma por hierarquia, por distância e por encaixe do grafo. Nada disso prova empunhadura no cliente."""
    E, C, s = ctx.rig.E, medir.corpo(ctx.rig.E), LADOS[lado]
    if 'mao' + s not in C:
        return dict(estado='mão sem osso correspondente')
    mao = C['mao' + s]
    baixo, da_mao = {n.lower(): i for i, n in enumerate(E.nomes)}, set(E.descendentes(mao))
    encaixes = []
    for e in eventos:
        if e['tipo'] == 'JointSnap':
            fim = np.inf if e['fim'] is None else e['fim']
            para = baixo.get(str(e.get('mJointNameToSnapTo')).lower())
            encaixes.append(dict(osso=e.get('mJointNameToOverride'), encaixa_em=e.get('mJointNameToSnapTo'), inicio=e['inicio'], fim=e['fim'], de=e.get('de'),
                                 no_intervalo=sum(e['inicio'] <= q <= fim for q in f), alvo_desce_desta_mao=None if para is None else para in da_mao))
    armas = []
    for k, p in enumerate(ctx.rig.pecas):
        if p['tipo'] != 'arma':
            continue
        i = p['ossos'][0]
        # O encaixe troca o lugar do osso, e os filhos dele vão junto: vale o do próprio osso ou do ancestral mais próximo.
        a, z = i, None
        while a >= 0 and z is None:
            z = next((x for x in encaixes if x['no_intervalo'] == len(f) and str(x['osso']).lower() == E.nomes[a].lower() and str(x['encaixa_em']).lower() in baixo), None)
            a = a if z else int(E.pai[a])
        j, A = baixo[z['encaixa_em'].lower()] if z else i, pose['W'][f, i]
        inverte = lambda x: np.linalg.inv(x) if np.abs(np.linalg.det(x[:, :3, :3])).min() > 1e-9 else np.full((len(f), 4, 4), np.nan)
        if z:
            A = pose['W'][f, j] @ inverte(pose['W'][f, a]) @ A
        visivel, visibilidade = _aparicao(ctx.rig, k, pose, _visivel((ctx.subs or {}).get(p['nome']), ctx.some, eventos, len(pose['W'])), f)
        if z and visibilidade['escala_zero'] + visibilidade['escala_zero_em_parte']:       # não se sabe se o encaixe também troca a escala
            visivel = None
        M = inverte(pose['W'][f, mao]) @ A
        d = np.linalg.norm(A[:, :3, 3] - pose['W'][f, mao, :3, 3], axis=1)
        solto = float(np.linalg.norm(np.ptp(M[:, :3, 3], axis=0)))
        giro = float(md.entre(quat(orto(M[:, :3, :3])), quat(orto(M[:1, :3, :3]))).max()) if np.isfinite(M).all() else np.nan
        armas.append(_limpo(dict(osso=E.nomes[i], encaixado_em=E.nomes[j] if z else None, desce_desta_mao=j in da_mao, distancia_m=[d.min(), d.max()], desliza_m=solto, gira_graus=giro,
                                 acompanha_a_mao=bool(solto < .01 and giro < 2) if len(f) > 1 and np.isfinite([solto, giro]).all() else None, submalhas=(ctx.subs or {}).get(p['nome']), visivel=visivel, visibilidade=visibilidade)))
    armas.sort(key=lambda x: x['distancia_m'][0] if x['distancia_m'][0] is not None else np.inf)
    return dict(ossos={k: E.nomes[C[k + s]] for k in ('ombro', 'cotovelo', 'mao') if k + s in C}, abaixo_da_mao=[E.nomes[i] for i in sorted(da_mao - {mao})][:24], armas=armas[:6], armas_no_rig=len(armas),
                encaixes=encaixes, geometria=fase_visual.vinculo(ctx.corpo(), lado), limite='acompanhar a mão é evidência geométrica. A empunhadura no cliente não foi confirmada')


def _transicoes(ctx, clipes, k=None, limite=8):
    """Misturas do grafo que entram ou saem destes clipes. Com uma peça, o salto da ponta entre o último quadro de um e o primeiro do outro."""
    if not ctx.w:
        return dict(estado='sem o BIN local')
    alvo, r, total = {_hash(c) for c in clipes}, [], 0
    por, pontas = {f"{_hash(x['clipe']):08x}": x for x in ctx.L}, {}

    def ponta(h, fim):
        if (h, fim) not in pontas:
            x = por.get(f'{h:08x}')
            L = _folhas({y['clipe'].lower(): y for y in ctx.L}, x)[0] if x else []
            pontas[h, fim] = None
            if len(L) == 1 and int(L[0][0]['anm'], 16) in ctx.w.blocos:            # com variantes não há um só quadro final
                p = _pose(ctx.w.ler(int(L[0][0]['anm'], 16)), ctx.rig.E)
                if not p['aditivo']:
                    with np.errstate(all='ignore'):
                        s = _sinais(ctx.rig, p, _ritmo(L[0][0]))
                    pontas[h, fim] = s['D'][len(p['W']) - 1 if fim else 0, k]
        return pontas[h, fim]

    for e in _bin_do_grafo(ctx.db, ctx.w, ctx.slot['grafo'])[1].entradas:
        for q, x in fm.valor(e, 'mBlendDataTable', []) or []:
            a, b = q >> 32, q & 0xffffffff
            if a not in alvo and b not in alvo:
                continue
            total += 1
            passagem = fm.valor(x, 'mClipName')
            r.append(dict(de=_nome(a), para=_nome(b), ms=None if passagem else round(float(fm.valor(x, 'mTime', .2) or 0) * 1000, 1), passagem=_nome(passagem) if passagem else None, _h=(a, b)))
    contagem = dict(total=total, com_passagem=sum(bool(x['passagem']) for x in r), corte_seco=sum(x['ms'] == 0 for x in r))
    r.sort(key=lambda x: (sum(bool(re.fullmatch('[0-9a-f]{8}', x[k])) for k in ('de', 'para')), bool(x['passagem']), x['ms'] or 0, x['de'], x['para']))      # as de nome conhecido primeiro
    for x in r[:limite]:
        a, b = x['_h']
        if k is not None and not x['passagem']:
            u, v = ponta(a, True), ponta(b, False)
            x['salto_ponta'] = None if u is None or v is None else _limpo(np.linalg.norm(u - v))
    return dict(contagem, mostradas=[{k: v for k, v in x.items() if k != '_h'} for x in r[:limite]],
                nota='salto_ponta em comprimentos da peça, do último ao primeiro quadro. O jogo pode sair de qualquer quadro. Vazio: há variantes, aditivo ou ANM ausente. Sem par definido vale o padrão do motor')


def _medidas_da_base(ctx, x, pecas):
    """O que lol.sqlite e curvas.sqlite já têm deste conteúdo, com a procedência."""
    origem, m = _da_base(ctx.db, [x['conteudo']], ctx.rig_id, ctx.slot, {x['conteudo']: [_ritmo(x)]}, gravar=False)[x['conteudo']]
    curvas = _tem_curva([x['conteudo']])
    r = dict(origem=origem, vale_neste_rig=origem in ('propria', 'mesmo_rig'), curva=None if curvas is None else x['conteudo'] in curvas)
    if m is None:
        return r
    r.update(medida_em=f"{m['ch']}/{m['skin']}", fps=m['fps'], valores={})
    regioes = dict(braco='bracos', mao='bracos', perna='pernas', pe='pernas', coluna='tronco', quadril='tronco', cabeca='cabeca')
    for p in pecas:
        if p['tipo'] in regioes and p['metodo'] == 'corpo':
            lado = {'esquerdo': 'E', 'direito': 'D'}.get(p['lado'])
            for t in ('medidas', 'tempos'):
                y = ctx.db.execute(f'SELECT * FROM {t} WHERE conteudo=?', (x['conteudo'],)).fetchone()
                for c in referencias.REGIOES[regioes[p['tipo']]]['medidas'] if y else ():
                    outro = re.match(r'(?:braco|perna)([ED])_', c)
                    if c in y.keys() and y[c] is not None and not (lado and outro and outro[1] != lado):
                        r['valores'][c] = y[c]
        else:
            y = ctx.db.execute('SELECT * FROM cadeias WHERE conteudo=? AND cadeia=?', (x['conteudo'], p['nome'])).fetchone()
            r['valores'][p['nome']] = {c: y[c] for c in y.keys() if y[c] is not None and c not in ('conteudo', 'ch', 'categoria', 'cadeia')} if y else None
    return r


def _detalhar(ctx, x, caminho, rig, quais, o, series):
    """Um clipe que toca um ANM: identidade, eventos, medidas e, se a peça foi pedida, a série no intervalo."""
    fps = _ritmo(x)
    r = dict(clipe=x['clipe'], caminho=caminho, categoria=x['categoria'], anm=x['anm'], conteudo=x['conteudo'], tique=x['tique'], fps=fps, tique_declarado=bool(x['tique']),
             trilha=x['trilha'], modo_trilha=x['modo'], mascara=x['mascara'], sincronia=x['fase'], marcas=x['marcas'])
    ev = ctx.eventos(x['clipe'])
    if not ctx.w or int(x['anm'], 16) not in ctx.w.blocos:
        r['estado'] = 'anm_inacessivel'
        r['curva_da_base'] = _so_curva(ctx, x, o)
        return r | dict(eventos=dict(Counter(e['tipo'] for e in ev)))
    d = ctx.w.ler(int(x['anm'], 16))
    pose = _pose(d, rig.E)
    n = len(pose['W'])
    r.update(estado='ok', conteudo_confere=_conteudo(d) == x['conteudo'], quadros=n, duracao_ms=round((n - 1) * 1000 / fps, 2), fps_do_arquivo=pose['fps'], aditivo=pose['aditivo'], ossos_com_trilha=int(pose['trilha'].sum()))
    if pose['aditivo']:
        r['aviso'] = 'aditivo: pose somada ao repouso, não ao clipe de baixo'
    grupos, detector = [list(range(n))], 'clipe'
    if o['fase'] != 'clipe':
        grupos, detector = _apoios(ctx, x, pose, o['fase'])
    r.update(fase=o['fase'], detector=detector, janela=[o['inicio'], o['fim']])
    janelas = [_recortar(g, o['inicio'], o['fim']) for g in grupos]
    r['intervalos'] = [dict(evento=[g[0], g[-1]], quadros=[f[0], f[-1]], n=len(f), ms=[round(f[0] * 1000 / fps, 2), round(f[-1] * 1000 / fps, 2)], cruza_ciclo=f[-1] < f[0], estado='ok' if len(f) > 1 else 'amostra_insuficiente') for g, f in zip(grupos, janelas)]
    if o['fase'] != 'clipe' and any((b[0] - a[-1]) % max(n - 1, 1) == 2 for a in grupos for b in grupos if a is not b):
        r['aviso_fase'] = 'apoios separados por um só quadro podem ser o mesmo contato. As frações valem para cada trecho detectado'
    if not grupos:
        r['estado'] = 'fase_indisponivel'
    r['eventos'] = dict(total=len(ev), tipos=dict(Counter(e['tipo'] for e in ev)))
    if series and grupos:
        dentro = {q for f in janelas for q in f}
        r['eventos']['no_intervalo'] = [e for e in ev if e['tipo'] != 'SubmeshVisibility' and any(e['inicio'] <= q <= (np.inf if e['fim'] is None else e['fim']) for q in dentro)][:20]
    with np.errstate(all='ignore'):
        m = ctx.medida(x) if rig is ctx.rig else None
        A = _matriz(m) if m else _resumir(rig, pose, fps)[0]
        s = _sinais(rig, pose, fps) if series and grupos and n >= 3 else None
    r['medida_por'] = 'índice' if m else 'agora, fora do índice'
    r['pecas'] = []
    for k in quais:
        p = rig.pecas[k]
        subs = (ctx.subs or {}).get(p['nome']) if rig is ctx.rig else None
        v = _visivel(subs, ctx.some, ev, n)
        visivel, visibilidade = _aparicao(rig, k, pose, v)
        y = dict(peca=p['nome'], **_metricas(A[k]), visivel=visivel, visibilidade=visibilidade)
        if series:
            y.update(ossos=[rig.E.nomes[i] for i in p['ossos']], base='mundo' if p['base'] < 0 else rig.E.nomes[p['base']], comprimento_repouso_m=_limpo(rig.comp[k]), submalhas=subs)
            if s:
                with np.errstate(all='ignore'):
                    y['series'] = [_serie(rig, k, pose, s, f, fps) for f in janelas]
            if grupos:
                no_trecho = [_aparicao(rig, k, pose, v, f) for f in janelas]
                y['visivel_no_intervalo'] = [a for a, _ in no_trecho]
                visibilidade['no_intervalo'] = [b for _, b in no_trecho]
            if p['tipo'] in ('braco', 'mao') and p['lado'] and p['metodo'] == 'corpo' and grupos:
                f = [q for w in janelas for q in w]
                y['vinculos_mao'] = _vinculos(ctx, pose, p['lado'], f, ev)
            if p['tipo'] in ('braco', 'perna') and grupos and n >= 2:
                c = ctx.corpo()
                Y = sinais.medir_sinais(c['E'], pose['W'], c['C'], c['alt'])
                L = f"{p['tipo']}{'E' if p['lado'] == 'esquerdo' else 'D'}_"
                y['canais'] = dict(nomes=[z for z in sinais.CANAIS if z.startswith(L)], valores=[_limpo(Y[f][:, [i for i, z in enumerate(sinais.CANAIS) if z.startswith(L)]]) for f in janelas])
                if p['tipo'] == 'braco':
                    y['contra_perna_oposta'] = [{z: w[z] for z in ('amplitude', 'velocidade_max', 'pico_frame', 'perna_pico_frame', 'atraso_ms', 'cotovelo_graus')}
                                                for w in local.medir(Y, fps, p['lado'], janela=(o['inicio'], o['fim']), grupos=grupos)['janelas']]
        r['pecas'].append(y)
    if series:
        r['base'] = _medidas_da_base(ctx, x, [rig.pecas[k] for k in quais])
    return r


def _so_curva(ctx, x, o):
    """Sem o ANM local, a curva guardada ainda responde pelo braço. O apoio vira estimativa pelo tornozelo."""
    try:
        serie = sinais.por_id(x['conteudo'])
    except (sqlite3.Error, SystemExit, ValueError):
        serie = None
    if serie is None or o['lado'] not in LADOS or CORPO.get(normal(o['componente'] or '').split(' ')[0]) not in ('braco', 'mao'):
        return None
    origem = _da_base(ctx.db, [x['conteudo']], ctx.rig_id, ctx.slot, {x['conteudo']: [_ritmo(x)]}, gravar=False)[x['conteudo']][0]
    ciclo, fps, Y = serie
    return dict(origem=origem, detector='tornozelo relativo, confiança baixa', **local.medir(Y, fps, o['lado'], o['fase'], (o['inicio'], o['fim']), ciclo=ciclo, detalhe=True))


def _opcoes(opcoes):
    estranhas = set(opcoes) - set(OPCOES)
    if estranhas:
        raise ValueError('opção desconhecida: ' + ', '.join(sorted(estranhas)))
    o = {k: opcoes.get(k) for k in OPCOES}
    if o['lado']:
        o['lado'] = {'esquerda': 'esquerdo', 'direita': 'direito'}.get(o['lado'].lower(), o['lado'].lower())
        if o['lado'] not in LADOS:
            raise ValueError('lado deve ser esquerdo ou direito')
    o['fase'] = normal(o['fase'] or 'clipe').replace(' ', '_')
    if o['fase'] not in FASES:
        raise ValueError('fase deve ser ' + ', '.join(FASES))
    o['inicio'], o['fim'] = (float(p if v is None else v) for v, p in ((o['inicio'], 0), (o['fim'], 1)))
    if not 0 <= o['inicio'] < o['fim'] <= 1:
        raise ValueError('inicio e fim são frações da fase, de 0 a 1 e em ordem crescente (35 a 65 % = 0.35 e 0.65)')
    if not o['clipe'] and (o['fase'] != 'clipe' or (o['inicio'], o['fim']) != (0, 1)):
        raise ValueError('fase, inicio e fim exigem um clipe')
    return o


def consultar(db, slot, **opcoes):
    """Sem opções: o que há no slot. Com peça e sem clipe: a peça em todos os clipes. Com clipe: todas as variantes que ele toca, e as séries se a peça foi pedida.

    clipe: nome, ou hash de ANM ou de conteúdo. osso: nome exato. lado: esquerdo, direito. componente: tipo (braco, mao, perna, pe, coluna, cabeca, quadril, arma, tentaculo, cauda...) ou nome da peça.
    fase: clipe, apoio_direito, apoio_esquerdo. inicio e fim: frações da fase. Nunca troca o clipe pedido por outro: se ele não existe, diz e lista os parecidos. Não grava nada.
    """
    slot, o = dict(slot), _opcoes(opcoes)
    r = dict(id=f"{slot['ch']}/{slot['skin']}", versao=VERSAO, pedido={k: v for k, v in o.items() if opcoes.get(k) is not None})
    x = db.execute('SELECT dados FROM idx.mov_slots WHERE ch=? AND skin=?', (slot['ch'], slot['skin'])).fetchone()
    indice = json.loads(x['dados']) if x else None
    if indice and indice['versao'] != VERSAO:
        indice = dict(estado='desatualizado', versao=indice['versao'])
    r['indice'] = (indice or {}).get('estado', 'nao_indexado')
    if _estado_do_slot(slot):
        return r | dict(estado=_estado_do_slot(slot))
    ctx = _Contexto(db, slot)
    if ctx.rig is None:
        r.update(aviso='sem o modelo no WAD local: ' + (ctx.fonte if not ctx.w else 'SKL ausente'))
    r['rig'] = ctx.rig_id
    r['procedencia'] = dict(patch=next((x[0] for x in db.execute("SELECT valor FROM meta WHERE chave='patch'")), None), medida=MEDIDA, wad=ctx.fonte if ctx.w else None, grafo=slot['grafo'], grafo_bin=ctx.grafo['bin'], skl=slot['skl'], skn=slot['skn'], chroma=bool(slot['chroma']))
    rig, series = ctx.rig, bool(o['osso'] or o['componente'] or o['lado'])
    quais, leitura, o['lado'] = _filtrar(ctx.pecas, o['componente'], o['lado'])
    if o['osso'] and rig:
        baixo = {n.lower(): i for i, n in enumerate(rig.E.nomes)}
        i = baixo.get(o['osso'].lower())
        if i is None:
            return r | dict(estado='osso_ausente', parecidos=_parecidos(o['osso'], rig.E.nomes))
        r['pecas_com_o_osso'] = [p['nome'] for p in ctx.pecas if i in p['ossos']]
        rig = Rig(rig.E, [dict(nome=rig.E.nomes[i], tipo='osso', lado=_lado(rig.E.nomes[i]), ossos=[i], base=int(rig.E.pai[i]), metodo='osso pedido', ancorada=rig.E.pai[i] >= 0)])
        quais, leitura = [0], dict(osso='relativo ao pai')
    elif series and ctx.pecas and not quais:
        falta = [n for n in ctx.faltam if normal(o['componente'] or '').split(' ')[0].rstrip('s') in n and (not o['lado'] or o['lado'] in n or '_' not in n)] if o['componente'] else []
        return r | dict(estado='osso_sem_correspondencia' if falta else 'componente_ausente', partes_sem_osso=falta or ctx.faltam, pecas=[p['nome'] for p in ctx.pecas])
    if leitura:
        r['leitura'] = leitura
    if o['clipe']:
        return _limpo(_por_clipe(ctx, r, rig, quais, o, series))
    if series:
        return _limpo(r | _por_peca(ctx, rig, quais))
    return _limpo(r | dict(estado='ok', contagens=indice, colunas=['clipe', 'tipo', 'categoria', 'anm', 'conteudo', 'fps', 'filhos'],
                           clipes=[[x['clipe'], x['tipo'], x['categoria'], x['anm'], x['conteudo'], _ritmo(x) if x['anm'] else None, json.loads(x['filhos'] or 'null')] for x in ctx.L],
                           pecas=[dict(nome=p['nome'], tipo=p['tipo'], lado=p['lado'], ossos=len(p['ossos']), submalhas=(ctx.subs or {}).get(p['nome'])) for p in ctx.pecas], partes_sem_osso=ctx.faltam))


def _por_clipe(ctx, r, rig, quais, o, series):
    achados, como = _achar(ctx.L, o['clipe'])
    if not achados:
        outros = [x['skin'] for x in ctx.db.execute('SELECT DISTINCT s.skin FROM skins s JOIN clipes c ON c.grafo=s.grafo WHERE s.ch=? AND s.chroma=0 AND lower(c.clipe)=lower(?) ORDER BY 1', (ctx.slot['ch'], o['clipe']))]
        no_bin = f"{_hash(o['clipe']):08x}" in ctx.grafo['clipes'] if ctx.grafo['clipes'] else None
        return r | dict(estado='clipe_ausente', no_bin=no_bin, parecidos=_parecidos(o['clipe'], [x['clipe'] for x in ctx.L]), existe_em_outras_skins=outros,
                        aviso='Nada foi medido no lugar. Os parecidos são outros clipes e as outras skins têm outro grafo')
    if como != 'nome':
        r['achado_por'] = como
    por, folhas, faltam = {x['clipe'].lower(): x for x in ctx.L}, {}, []
    for x in achados:
        a, b = _folhas(por, x)
        faltam += b
        for y, c in a:
            folhas.setdefault(y['clipe'], (y, c))
    folhas = list(folhas.values())
    r.update(estado='ok' if folhas else 'sem_folha', clipe=[dict(nome=x['clipe'], tipo=x['tipo'], categoria=x['categoria']) for x in achados], variantes=len(folhas))
    if len(folhas) > 1:
        r['aviso'] = 'O nome pedido toca mais de um arquivo. Cada variante sai separada, com a condição que a escolhe. Fixe uma pelo nome'
    if faltam:
        r['filhos_ausentes_no_grafo'] = faltam
    if rig is None:
        r['estado'] = 'sem_modelo'
        r['variantes'] = [dict(clipe=y['clipe'], caminho=c, anm=y['anm'], conteudo=y['conteudo'], curva_da_base=_so_curva(ctx, y, o)) for y, c in folhas[:MAX_FOLHAS]]
        return r
    if series and len(quais) > MAX_PECAS:
        r['series_omitidas'] = f'{len(quais)} peças: as séries saem com até {MAX_PECAS}. Restrinja por nome, lado ou osso'
        series = False
    r['folhas'], r['folhas_omitidas'] = [], [y['clipe'] for y, _ in folhas[MAX_FOLHAS:]]
    for y, c in folhas[:MAX_FOLHAS]:
        try:
            r['folhas'].append(_detalhar(ctx, y, c, rig, quais, o, series))
        except FALHAS as e:
            r['folhas'].append(dict(clipe=y['clipe'], caminho=c, anm=y['anm'], estado='falha', motivo=f'{type(e).__name__}: {str(e)[:120]}'))
    nomes = {x['clipe'] for x in achados} | {y['clipe'] for y, _ in folhas}
    r['transicoes'] = _transicoes(ctx, nomes, quais[0] if series and len(quais) == 1 and rig is ctx.rig else None)
    r.update(unidades=UNIDADES, referencial='metros, Z para cima, frente em -Y, esquerda do personagem em +X. relativo: ponta vista da base, em comprimentos da peça. local: unidades do arquivo',
             limites='Apoio estimado, resolução de um quadro. O ANM não traz a física nem a mistura de trilhas do cliente.' + (' A skin troca de forma por nível: visibilidade só com a forma inicial.' if ctx.formas else ''))
    return r


def _por_peca(ctx, rig, quais):
    """A peça em cada animação do slot, pelo índice. Osso avulso não está no índice: peça o clipe."""
    if rig is not ctx.rig:
        return dict(estado='informe_o_clipe', aviso='osso avulso é medido na hora, clipe a clipe', clipes=[x['clipe'] for x in ctx.L if x['anm']])
    linhas, sem = [], []
    for x in ctx.L:
        m = ctx.medida(x) if x['anm'] else None
        if x['anm'] and m is None:
            sem.append(x['clipe'])
        elif m:
            A, ev = _matriz(m), ctx.eventos(x['clipe'])
            for k in quais:
                p = ctx.pecas[k]
                v = _visivel((ctx.subs or {}).get(p['nome']), ctx.some, ev, m['quadros'])
                # O índice não guarda a escala por quadro: só a peça desligada o clipe todo tem resposta.
                linhas.append([x['clipe'], p['nome'], x['categoria'], 0. if v is not None and not v.any() else None, *(_metricas(A[k])[c] for c in COLUNAS), None if v is None else round(float(v.mean()), 4)])
    return dict(estado='ok' if linhas else 'nao_indexado', colunas=['clipe', 'peca', 'categoria', 'visivel', *COLUNAS, 'visivel_no_grafo'], linhas=linhas[:MAX_LINHAS], linhas_total=len(linhas), nao_indexados=sem, unidades=UNIDADES,
                aviso='visivel_no_grafo é só a submalha ligada. O índice não guarda a escala quadro a quadro: visivel vazio pede a consulta do clipe')


# A medida de um ANM só vence com a conta dela. A versão pública cobre também contagens, visibilidade e procedência.
MEDIDA = 'giro-todos.' + _alcance('Esqueleto', 'Rig', '_pecas', '_pose', '_resumir')
VERSAO = 'movimento-2.' + _alcance('indexar')
