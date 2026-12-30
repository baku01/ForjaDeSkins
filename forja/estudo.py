"""Leitura das animações da Riot no jogo instalado, lidas e jogadas fora: campeões, clipes do grafo e cinemática, para quem mede (ficha, réguas, índices)."""
import collections
from collections.abc import Mapping
from operator import index
import re
import sys
from functools import lru_cache
import numpy as np
from . import formatos as fm, nomes
from .projeto import hashes, pasta_do_jogo
from .anatomia import tipo_apendice
from .medidas import _qmul
from .grafo import arquivo_do, folhas
from .medidas import _defasa, _giro, entre
from .grafo import grafo_de

CLASSES = ('hashes.bintypes.txt', 'hashes.binfields.txt', 'hashes.binhashes.txt')


class _NomesBin(Mapping):
    """hash -> nome de classe, campo, clipe ou osso, do dicionário da comunidade. Sem ele, num clone novo ou sem rede, fica vazio: o nome é conforto, e quem mede segue pelo número."""

    def __init__(self):
        self.lidos = {}
        try:
            self.pasta = [hashes(f) for f in CLASSES][0].parent                # baixa o que faltar
        except (SystemExit, OSError):
            self.pasta = None
            print('sem o dicionário de nomes: clipe e osso aparecem como número. ./f extrair NOME o baixa', file=sys.stderr)

    def __iter__(self):
        return iter(()) if self.pasta is None else nomes.chaves(self.pasta, CLASSES)

    def __len__(self):
        return sum(1 for _ in self)

    def __getitem__(self, h):
        try:
            h = index(h)
        except TypeError:
            raise KeyError(h) from None
        if self.pasta is None or not 0 <= h <= 0xffffffff:
            raise KeyError(h)
        if h not in self.lidos:
            self.lidos[h] = next((a[0] for a in map(str.split, nomes.procurar(self.pasta, h, CLASSES)) if len(a) == 1), None)
        if self.lidos[h] is None:
            raise KeyError(h)
        return self.lidos[h]


@lru_cache
def nomes_bin():
    return _NomesBin()


def nome(h):
    return nomes_bin().get(h, f'{h:08x}') if isinstance(h, (int, np.integer)) else h


@lru_cache
def nomes_anm():
    """hash do caminho -> (campeão, pasta da skin, nome do clipe sem prefixo)"""
    t = {}
    with open(hashes(), encoding='utf8') as h:
        for l in h:
            if '/animations/' in l and l.endswith('.anm\n'):
                k, p = l.rstrip().split(' ', 1)
                m = re.match(r'assets/characters/([^/]+)/(?:skins/([^/]+)/)?animations/(.+)\.anm$', p.lower())
                if m:
                    t[int(k, 16)] = (m[1], m[2] or 'base', re.sub(rf'^{m[1]}_|^(skin|base)\d*_', '', re.sub(rf'^{m[1]}_', '', m[3].rsplit('/', 1)[-1])))
    return t


CATEGORIAS = (                                                   # a primeira que casar vale; nomes reais dos arquivos e dos clipes
    ('virada', r'(^|_)turn(_|$|\d|l|r)|turn_?(left|right)|_turn'), ('morte', r'death|die'), ('recall', r'recall|teleport'),
    ('emote', r'dance|joke|taunt|laugh|emote|celebr|toast'), ('renasce', r'respawn|spawn'),
    ('critico', r'crit'),
    ('sai_do_ataque', r'(attack|crit).*(to_?(run|idle|walk|move))'), ('sai_da_magia', r'(spell|ult|cast|^[qwer]_).*to_?(run|idle|walk|move)'),
    ('entra_na_corrida', r'idle.*(to|2)_?run|(run|haste).*(_in$|_into|_start|_intro|_runin$|_trans)|^in_?to_?run|to_run$'), ('sai_da_corrida', r'(run|haste).*(to|2)_?idle|run.*(_out|_stop|_end|idlein$)|idle_?(in|enter|into)|to_?idle$'),
    ('ataque', r'attack|^aa\d|basic'), ('magia', r'spell|^[qwer]\d?(_|$)|ult|cast|dash|channel'),
    ('anda', r'walk|run_?slow|run_?injured|stalk'), ('corre_rapido', r'run_?(fast|haste|sprint|homeguard)|homeguard|haste|sprint'), ('corre', r'run'), ('parado_variante', r'idle_?([2-9]|1[0-9]|var|fidget|b$|c$)'), ('parado', r'idle'))


def categoria(clipe):
    c = clipe.lower()
    return next((k for k, r in CATEGORIAS if re.search(r, c)), 'outro')


def campeoes():
    return {p.name[:-11].lower(): p for p in sorted((pasta_do_jogo() / 'DATA/FINAL/Champions').glob('*.wad.client')) if '.' not in p.name[:-11] and p.name != 'TFTChampion.wad.client'}


@lru_cache(2)
def _wads(pasta, _hora):
    return {p.name[:-11].lower(): p for p in sorted(pasta.glob('*.wad.client')) if '.' not in p.name[:-11]}


def wad_catalogo(nome):
    """WAD de qualquer modelo da base, inclusive o auxiliar TFTChampion, que não é campeão. A pasta só é relida quando a lista de arquivos muda."""
    pasta = pasta_do_jogo() / 'DATA/FINAL/Champions'
    return _wads(pasta, pasta.stat().st_mtime_ns)[nome]


def categoria_do(clipes, h, cache):
    """Pelo nome do clipe no grafo; se o nome não é conhecido, pelo nome do arquivo que ele toca."""
    if h not in cache:
        n = nomes_bin().get(h)
        k = categoria(n) if n else 'outro'
        if k == 'outro':
            for c in folhas(clipes, h)[:1]:
                p = arquivo_do(c)
                q = nomes_anm().get(p if isinstance(p, int) else fm.hash_caminho(p.lower()))
                k = categoria(q[2]) if q else k
        cache[h] = k
    return cache[h]


# ------------------------------------------------------------------------------------------------------------------ cinemática
FREQ, AMORT = np.array([.4, .6, .9, 1.3, 1.8, 2.5, 3.5, 5., 7.]), np.array([.15, .3, .5, .8, 1.2, 1.8])


def _osc(u, fps, ciclo):
    """Resposta de cada mola-amortecedor da grade ao empurrão u (n, d). -> (grade, n, d)"""
    n = len(u)
    if ciclo:
        x, corte = u, slice(0, n)
    else:
        z = np.zeros((int(2.5 * fps), u.shape[1]))
        x, corte = np.r_[z[:int(.3 * fps)], u, z], slice(int(.3 * fps), int(.3 * fps) + n)
    w = 2 * np.pi * np.fft.rfftfreq(len(x), 1 / fps)
    F = np.fft.rfft(x, axis=0)
    w0, z = (2 * np.pi * FREQ)[:, None, None], AMORT[None, :, None]
    G = 1 / (w0 ** 2 - w ** 2 + 2j * z * w0 * w)                                  # (f, z, w)
    return np.fft.irfft(G.reshape(-1, len(w))[..., None] * F[None], len(x), axis=1)[:, corte]


NAO_E_APENDICE = r'(?i)spine|neck|buff|thumb|index|middle|ring|pinky|finger|toe|grnd|ground|roll|mini|arm|leg_|hip|knee|elbow|hand|foot|clav|shoulder|jaw|eye|brow|lip|mouth|cam|snap|twist|helper|root|weapon|cheek|tongue|_vfx|fx_|locator|_loc|mask|prop'


def correntes(E, maximo=10):
    """Cadeias de apêndice, mesmo quando o esqueleto não as liga (Evelynn: cada osso da cauda é filho solto): mesmo nome com número crescente,
    trechos que se continuam viram um só. -> [([ossos da base à ponta], osso do CORPO que a carrega)]"""
    from .anatomia import partes
    grupos = collections.defaultdict(list)
    for i, n in enumerate(E.nomes):
        m = re.search(r'\d+(?!.*\d)', n)
        if m and (not re.search(NAO_E_APENDICE, n) or re.fullmatch(r'[LRC]_Arm\d+', n)):               # os tentáculos do Vel'Koz chamam-se Arm1 a Arm16
            grupos[n[:m.start()] + '#' + n[m.end():]].append((int(m[0]), i))
        m = re.fullmatch(r'(.+?)(?:_([a-pA-P]))?(_SKN)?', n)                                           # campeões antigos contam em letras: tail, tail_b, tail_c
        if m and not re.search(r'\d', n) and not re.search(NAO_E_APENDICE, m[1] + '_') and not re.search('(?i)grnd|leg|attach|_un', n):
            grupos[m[1].lower() + '_@' + (m[3] or '')].append((ord((m[2] or 'a').lower()) - 97, i))
    r = [[i for _, i in sorted(g)] for g in grupos.values() if len(g) >= 2]
    P = E.bind[:, :3, 3]
    passo = lambda c: np.linalg.norm(np.diff(P[c], axis=0), axis=-1)
    r = [c for c in r if passo(c).min() > 1e-4 and passo(c).max() < 6 * np.median(passo(c))]        # numerados mas espalhados (pedras, adereços) não são cadeia
    junta = True
    while junta:
        junta = False
        for a in r:
            for b in r:
                if a is not b and tipo_apendice(E.nomes[a[0]]) == tipo_apendice(E.nomes[b[0]]) and (E.pai[b[0]] == a[-1] or np.linalg.norm(P[b[0]] - P[a[-1]]) < 1.3 * np.median(passo(a))) and np.linalg.norm(P[b[-1]] - P[a[0]]) > np.linalg.norm(P[a[-1]] - P[a[0]]):
                    r = [c for c in r if c is not a and c is not b] + [a + b]
                    junta = True
                    break
            if junta:
                break
    corpo = {i for k, i in partes(E).items() if i is not None} or {next((i for i, n in enumerate(E.nomes) if re.fullmatch('(?i)(c_)?(root|pelvis)(_skn)?', n)), 0)}
    fim = []
    for c in r:
        reto = np.linalg.norm(P[c[-1]] - P[c[0]]) / max(passo(c).sum(), 1e-6)
        if len(c) < 3 or reto < .25 or re.fullmatch(r'[LRC]_Arm\d+', E.nomes[c[0]]) and len(c) < 8:
            continue
        b = int(E.pai[c[0]])
        while b >= 0 and b not in corpo:
            b = int(E.pai[b])
        if b < 0:                                                 # solta do corpo no esqueleto: quem a carrega é a parte mais perto da raiz dela
            b = min(corpo, key=lambda i: np.linalg.norm(P[i] - P[c[0]]))
        fim.append((c, b))
    return sorted(fim, key=lambda x: (tipo_apendice(E.nomes[x[0][0]]) == 'outro', -passo(x[0]).sum()))[:maximo]


class Lei:
    """Uma lei só para a cadeia em TODOS os clipes: mola-amortecedor empurrada pela aceleração da base. R² validado em clipes que não entraram no ajuste."""

    def __init__(self):
        self.a = [[np.zeros((len(FREQ) * len(AMORT), 6, 6)), np.zeros((len(FREQ) * len(AMORT), 6, 6)), np.zeros(6), 0] for _ in range(2)]

    def soma(self, u, y, ciclo, fps, k):
        Z = _osc(u, fps, ciclo)
        Z = Z - Z.mean(1, keepdims=True)
        Y = (y - y.mean(0)).reshape(len(y), 6)
        a = self.a[k % 2]
        a[0] += np.einsum('gni,gnj->gij', Z, Z)
        a[1] += np.einsum('gni,nj->gij', Z, Y)
        a[2] += (Y * Y).sum(0)
        a[3] += len(y)

    def ajuste(self):
        r = []
        if min(a[3] for a in self.a) < 30:
            return None
        for i, fora in ((slice(0, 3), 'meio'), (slice(3, 6), 'ponta')):
            nota, B = np.zeros(len(FREQ) * len(AMORT)), None
            for k in (0, 1):
                T, V = self.a[k], self.a[1 - k]
                reg = np.eye(6) * 1e-3 * np.trace(T[0], axis1=1, axis2=2)[:, None, None] / 6 + np.eye(6) * 1e-12
                b = np.linalg.solve(T[0] + reg, T[1][..., i])
                sobra = V[2][i].sum() - 2 * np.einsum('gij,gij->g', b, V[1][..., i]) + np.einsum('gij,gik,gkj->g', b, V[0], b)
                nota += (1 - sobra / max(V[2][i].sum(), 1e-9)) / 2
            g = int(np.argmax(nota))
            A = self.a[0][0][g] + self.a[1][0][g]
            b = np.linalg.solve(A + np.eye(6) * (1e-3 * np.trace(A) / 6 + 1e-12), (self.a[0][1] + self.a[1][1])[g][:, i])
            r.append(dict(onde=fora, explica=round(float(nota[g]), 3), hz=float(FREQ[g // len(AMORT)]), amort=float(AMORT[g % len(AMORT)]), ganho=[[round(float(x), 3) for x in l] for l in b]))
        return r


# ------------------------------------------------------------------------------------------------------------------ viradas
def _sobre_o_repouso(E, R):
    """Um .anm aditivo (só diferenças) somado à pose de repouso: base @ diferença."""
    from .esqueleto import orto, quat
    n, M = len(R), np.array([fm.matriz_do_osso(o) for o in E.sk.ossos])
    P = np.array([np.linalg.inv(M[E.pai[i]]) @ M[i] if E.pai[i] >= 0 else M[i] for i in range(len(E))])
    q0 = np.tile(quat(orto(P[:, :3, :3])), (n, 1, 1))
    return E.fk(np.tile(P[:, :3, 3], (n, 1, 1)), _qmul(q0, np.where(np.linalg.norm(R, axis=-1, keepdims=True) < 1e-6, [0, 0, 0, 1.], R)), np.ones((n, len(E), 3)))
