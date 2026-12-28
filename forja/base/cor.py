"""Cor das skins da Riot, medida na textura (pela área visível da malha) e no modelo desenhado na câmera do jogo; e a nossa skin na mesma régua.

Escopo: as skins de base/dados/skins_foco.json com "entra" (lendárias, ultimate, exaltadas, transcendentes e míticas com animação própria) e a skin 0 de cada campeão.
  python -m forja.base.cor extrair [campeão ...]     mede o que falta: 2 processos, grava campeão a campeão, retoma de onde parou
  python -m forja.base.cor agregar                   base/dados/cor_padroes.json: percentis e pares com a base
  python -m forja.base.cor comparar skins/NOME       a nossa contra os percentis
Unidades: L = L* do CIELAB (0 a 100, D65); C = croma e h = matiz do OKLCH (C de 0 a uns 0,33; h em graus); dE = CIEDE2000. Valor e saturação do HSV em %.
Nada da Riot fica guardado: lê do WAD, mede e joga fora. Não há luz, material, fresnel nem brilho do jogo: a cor é a da textura de cor, como a Riot a pintou.
"""
import collections
import json
import struct
import math
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image
from . import BASE, banco
from .regua_cor import CORTES, _faixa, _na_regua, _p_sinal             # a conta da régua mora lá; os nomes continuam valendo aqui
from .. import formatos as fm
from ..esqueleto import Esqueleto, deformar, dir_interno, para_interno, rot
from ..formatos import H, campo, percorrer, valor

VERSAO = 2                                        # sobe quando a medida muda: refaz tudo
FOCO, PADROES = BASE / 'dados/skins_foco.json', BASE / 'dados/cor_padroes.json'
RARIDADES = ('base', 'mythic', 'legendary', 'ultimate', 'exalted', 'transcendent')
DISTANCIAS = (150, 75, 40)                        # altura do desenho na tela, em px: zoom de vitrine, de jogo e afastado
SUPER = 600                                       # o desenho é feito aqui e reduzido por média
LADO = 170                                        # px de cada quadrinho das folhas de conferência
INCLINA = np.radians(56)
OLHO = np.array([0, -np.cos(INCLINA), np.sin(INCLINA)])
REGIOES = ('cabeca', 'tronco', 'braco', 'perna', 'arma', 'solta')
# outro personagem do WAD que É o campeão transformado (o resto do WAD é invocação, armadilha, projétil)
TRANSFORMA = re.compile(r'gnarbig|elisespider|nidaleecougar|shyvanadragon|swaindemonform|quinnvalor|nasusult|rammuspb|rammusdbc|kledrider|kledmount|sonadjgenre0\d')
CHAO = {'rift': ('Map11', r'assets/maps/kitpieces/srs/base/textures/ground_[a-e]\d_[a-z]+_a\.tex'),
        'aram': ('Map12', r'assets/maps/kitpieces/howling_abyss/textures/structure_(lane_ground|lane_stairs|base_ground|middlehole)\.tex'),
        'aram_aguas': ('Map12', r'assets/maps/kitpieces/bilgewater/base/textures/bw_ground_lane_[abd]\.tex')}


# ------------------------------------------------------------------ espaços de cor
_XYZ = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]])
_BRANCO = _XYZ.sum(1)                              # D65 dos próprios primários: cinza dá a = b = 0
_M1 = np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566], [.0883024619, .2817188376, .6299787005]])
_M2 = np.array([[.2104542553, .7936177850, -.0040720468], [1.9779984951, -2.4285922050, .4505937099], [.0259040371, .7827717662, -.8086757660]])


def linear(c):
    """sRGB 0..1 -> luz linear"""
    c = np.asarray(c, float)
    return np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(np.asarray(c, float), 0, None)
    return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)


def lab(c):
    """sRGB 0..1 -> CIELAB D65"""
    t = linear(c) @ _XYZ.T / _BRANCO
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def oklab(c):
    return np.cbrt(linear(c) @ _M1.T) @ _M2.T


def de_oklab(o):
    """OKLab -> sRGB 0..1, cortado no gamut"""
    return np.clip(srgb((np.asarray(o, float) @ np.linalg.inv(_M2).T) ** 3 @ np.linalg.inv(_M1).T), 0, 1)


def oklch(c):
    o = oklab(c)
    return np.stack([o[..., 0], np.hypot(o[..., 1], o[..., 2]), np.degrees(np.arctan2(o[..., 2], o[..., 1])) % 360], -1)


def hsv(c):
    """-> matiz em graus, saturação e valor 0..1"""
    c = np.asarray(c, float)
    M, m = c.max(-1), c.min(-1)
    d = np.where(M - m > 1e-12, M - m, 1)
    r, g, b = np.moveaxis(c, -1, 0)
    h = np.where(M == r, (g - b) / d % 6, np.where(M == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    return np.stack([np.where(M - m > 1e-12, h, 0), (M - m) / np.maximum(M, 1e-9), M], -1)


def ciede2000(x, y):
    """ΔE00 entre cores CIELAB (..., 3), com difusão do numpy. Sharma, Wu e Dalal 2005; kL = kC = kH = 1."""
    L1, a1, b1 = np.moveaxis(np.asarray(x, float), -1, 0)
    L2, a2, b2 = np.moveaxis(np.asarray(y, float), -1, 0)
    k7 = 25. ** 7
    c7 = ((np.hypot(a1, b1) + np.hypot(a2, b2)) / 2) ** 7
    G = .5 * (1 - np.sqrt(c7 / (c7 + k7)))
    a1, a2 = a1 * (1 + G), a2 * (1 + G)
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    cinza = C1 * C2 == 0
    dh = h2 - h1
    dh = np.where(cinza, 0, dh - 360 * (dh > 180) + 360 * (dh < -180))
    dL, dC, dH = L2 - L1, C2 - C1, 2 * np.sqrt(C1 * C2) * np.sin(np.radians(dh / 2))
    L, C, s = (L1 + L2) / 2, (C1 + C2) / 2, h1 + h2
    h = np.where(cinza, s, np.where(np.abs(h1 - h2) <= 180, s / 2, np.where(s < 360, (s + 360) / 2, (s - 360) / 2)))
    cos = lambda g: np.cos(np.radians(g))
    T = 1 - .17 * cos(h - 30) + .24 * cos(2 * h) + .32 * cos(3 * h + 6) - .20 * cos(4 * h - 63)
    SL, SC, SH = 1 + .015 * (L - 50) ** 2 / np.sqrt(20 + (L - 50) ** 2), 1 + .045 * C, 1 + .015 * C * T
    RT = -np.sin(np.radians(60 * np.exp(-((h - 275) / 25) ** 2))) * 2 * np.sqrt(C ** 7 / (C ** 7 + k7))
    return np.sqrt(np.maximum((dL / SL) ** 2 + (dC / SC) ** 2 + (dH / SH) ** 2 + RT * dC / SC * dH / SH, 0))


def hexa(c):
    return '#%02x%02x%02x' % tuple(int(round(float(x) * 255)) for x in np.clip(c, 0, 1))


def de_hexa(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255


# ------------------------------------------------------------------ contas
def quantis(x, w, q):
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return np.interp(np.asarray(q) / 100 * c[-1], c - w[o] / 2, x[o])


def _media(x, w):
    return float((x * w).sum() / max(w.sum(), 1e-12))


def _corr(x, y, w):
    x, y = x - _media(x, w), y - _media(y, w)
    d = math.sqrt(_media(x * x, w) * _media(y * y, w))
    return _media(x * y, w) / d if d > 1e-9 else 0.


def paleta(rgb, w, k=8, junta=.05):
    """Agrupa em OKLab, pesado por w. -> [{hex, pct, papel}] da maior para a menor; papel: primaria, secundaria, terciaria, destaque ou apoio.

    Partida sem sorteio: a cor mais comum, depois a mais distante das já escolhidas (assim o acento pequeno não some). Grupos a menos de `junta` viram um só.
    """
    o = oklab(rgb)
    q, inv = np.unique(np.round(o / .02).astype(int), axis=0, return_inverse=True)
    inv = inv.ravel()
    m = np.bincount(inv, w)
    x = np.stack([np.bincount(inv, w * o[:, i]) for i in range(3)], -1) / np.maximum(m, 1e-12)[:, None]
    x, m = x[m > 0], m[m > 0] / m.sum()
    c = [x[m.argmax()]]
    while len(c) < min(k, len(x)):
        d = ((x[:, None] - np.array(c)) ** 2).sum(-1).min(1)
        c.append(x[(d * m ** .5).argmax()])
    c = np.array(c)
    for _ in range(40):
        g = ((x[:, None] - c) ** 2).sum(-1).argmin(1)
        n = np.array([np.average(x[g == i], axis=0, weights=m[g == i]) if (g == i).any() else c[i] for i in range(len(c))])
        if np.abs(n - c).max() < 1e-5:
            break
        c = n
    p = np.bincount(g, m, len(c))
    c, p = c[p > 0], p[p > 0]
    while len(c) > 1:
        d = np.linalg.norm(c[:, None] - c, axis=-1) + 9 * np.eye(len(c))
        i, j = np.unravel_index(d.argmin(), d.shape)
        if d[i, j] >= junta:
            break
        c[i], p[i] = (c[i] * p[i] + c[j] * p[j]) / (p[i] + p[j]), p[i] + p[j]
        c, p = np.delete(c, j, 0), np.delete(p, j)
    s = np.argsort(-p)
    c, p = c[s], p[s]
    r = de_oklab(c)
    papel = ['primaria', 'secundaria', 'terciaria'][:len(c)] + ['apoio'] * (len(c) - 3)
    if len(c) > 2:                                             # destaque: pequeno, longe do resto e com cor ou claro
        L = lab(r)
        longe = (ciede2000(L[:, None], L[None]) * p).sum(1) / (1 - p).clip(.05)
        nota = np.where((np.arange(len(c)) > 0) & (p < .2) & (p > .004), longe * (.05 + np.hypot(c[:, 1], c[:, 2]) + .1 * c[:, 0]), 0)
        if nota.max() > 0:
            papel[int(nota.argmax())] = 'destaque'
    return [dict(hex=hexa(a), pct=round(100 * float(b), 2), papel=z) for a, b, z in zip(r, p, papel)]


def _da_paleta(P):
    return lab(np.array([de_hexa(x['hex']) for x in P])), np.array([x['pct'] for x in P]) / sum(x['pct'] for x in P)


def distancia(P, Q):
    """ΔE00 médio de cada cor de uma paleta à mais parecida da outra, nos dois sentidos, pesado pela área."""
    (a, p), (b, q) = _da_paleta(P), _da_paleta(Q)
    d = ciede2000(a[:, None], b[None])
    return float((d.min(1) * p).sum() + (d.min(0) * q).sum()) / 2


# moldes de Matsuda (Cohen-Or et al. 2006): setores (centro, largura) em graus, do mais fechado ao mais aberto
MOLDES = {'i': [(0, 18)], 'I': [(0, 18), (180, 18)], 'V': [(0, 93.6)], 'L': [(0, 18), (90, 79.2)], 'Y': [(0, 93.6), (180, 18)], 'T': [(0, 180)], 'X': [(0, 93.6), (180, 93.6)]}
NOME_MOLDE = dict(i='uma cor', I='uma cor e a oposta', V='vizinhas', L='uma cor e outra a 90 graus', Y='vizinhas e a oposta', T='meio círculo', X='duas famílias opostas', N='sem cor', livre='sem molde')


@lru_cache
def _mascaras():
    g = np.arange(360)
    r = {}
    for k, S in MOLDES.items():
        longe = np.min([np.maximum(np.abs((g - c + 180) % 360 - 180) - l / 2, 0) for c, l in S], 0)
        r[k] = np.stack([np.roll(longe, a) for a in range(360)])
        if k == 'L':                                           # o L espelhado também vale
            r[k] = np.concatenate([r[k], np.stack([np.roll(longe[::-1], a) for a in range(360)])])
    return r


def harmonia(h, C, w):
    """O molde mais fechado que contém 90 % da cor (área × croma). -> (letra, % dentro, desvio médio em graus)"""
    p = np.bincount(h.astype(int) % 360, w * C * (C > .03), 360)
    if (w * (C > .03)).sum() < .05 * w.sum():
        return 'N', 100., 0.
    p = p / p.sum()
    melhor = None
    for k, D in _mascaras().items():
        dentro = (D == 0) @ p
        i = int(dentro.argmax())
        x = (k, 100 * float(dentro[i]), float(D[i] @ p))
        if dentro[i] >= .9:
            return x
        if melhor is None or x[1] > melhor[1]:
            melhor = x
    return ('livre',) + melhor[1:]


def _tons(L, w, k=3):
    """k níveis de valor (k-médias em L*). -> [(L, fração)] do escuro ao claro"""
    c = quantis(L, w, (np.arange(k) + .5) / k * 100)
    for _ in range(30):
        g = np.abs(L[:, None] - c).argmin(1)
        n = np.array([np.average(L[g == i], weights=w[g == i]) if w[g == i].sum() > 0 else c[i] for i in range(k)])
        if np.abs(n - c).max() < 1e-3:
            break
        c = n
    p = np.bincount(g, w, k) / w.sum()
    return [(float(a), float(b)) for a, b in zip(c, p)]


def resumo(rgb, w, pre):
    """Tudo que se diz de um conjunto de cores com peso."""
    w = np.asarray(w, float)
    A, K, S = lab(rgb), oklch(rgb), hsv(rgb)
    L, C, h = A[:, 0], K[:, 1], K[:, 2]
    r = {f'L{q}': v for q, v in zip((5, 25, 50, 75, 95), quantis(L, w, (5, 25, 50, 75, 95)))}
    r['C50'], r['C90'] = quantis(C, w, (50, 90))
    r['a50'], r['b50'] = (quantis(A[:, i], w, (50,))[0] for i in (1, 2))
    r['V5'], r['V50'], r['V95'] = 100 * quantis(S[:, 2], w, (5, 50, 95))
    cor = S[:, 2] > .06                                        # quase preto não tem saturação que se veja
    r['S50'], r['S90'] = 100 * quantis(S[cor, 1], w[cor], (50, 90)) if cor.sum() > 9 else (0, 0)
    z = (w * C * np.exp(1j * np.radians(h))).sum()
    r['h'], r['h_junto'] = float(np.degrees(np.angle(z)) % 360), float(abs(z) / max((w * C).sum(), 1e-9))        # matiz médio e quanto as cores apontam para ele
    r['contraste'] = math.sqrt(max(_media(L * L, w) - _media(L, w) ** 2, 0))
    r['alcance'] = r['L95'] - r['L5']
    tem = C > .03
    q = np.cos(np.radians(h - 60))                             # 60 graus do OKLCH = laranja; 240 = azul
    r['quente'], r['frio'], r['neutro'] = (100 * _media(x.astype(float), w) for x in (tem & (q > 0), tem & (q <= 0), ~tem))
    r['temperatura'] = _media(C * q, w) / max(_media(C, w), 1e-6)
    r['molde'], r['molde_dentro'], r['molde_desvio'] = harmonia(h, C, w)
    t = _tons(L, w)
    for n, (a, b) in zip(('escuro', 'medio', 'claro'), t):
        r[f'tom_{n}_L'], r[f'tom_{n}_pct'] = a, 100 * b
    P = paleta(rgb, w)
    X, p = _da_paleta(P)
    r['paleta'], r['cores'] = P, len(P)
    r['hex1'], r['pct1'] = P[0]['hex'], P[0]['pct']
    d = next((x for x in P if x['papel'] == 'destaque'), None)
    r['destaque'], r['destaque_pct'] = (d['hex'], d['pct']) if d else (None, None)
    if len(P) > 1:
        D = ciede2000(X[:, None], X[None])
        r['paleta_dE'], r['paleta_dE_max'] = float((D * p[:, None] * p).sum() / (1 - (p * p).sum())), float(D.max())
        if d:
            r['destaque_dE'] = float(D[P.index(d), 0])
    return {f'{pre}_{k}': v for k, v in r.items()}


# ------------------------------------------------------------------ de onde vêm os arquivos
class DoJogo:
    """WAD de um campeão: lê por caminho ou por hash."""

    def __init__(self, wad):
        self.w, self.d = fm.Wad(wad), Path(tempfile.mkdtemp(prefix='cor_'))
        self.b, self.t, self.ef, self.poses = {}, {}, {}, {}

    def fecha(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def bytes(self, x):
        return self.w.ler(x if isinstance(x, int) else x.lower())

    def tem(self, x):
        return (x if isinstance(x, int) else fm.hash_caminho(x.lower())) in self.w.blocos

    def arq(self, x):
        p = self.d / 'x'
        p.write_bytes(self.bytes(x))
        return p

    def bin(self, x):
        k = x if isinstance(x, int) else x.lower()
        if k not in self.b:
            try:
                b = fm.Bin(self.bytes(k))
                self.b[k] = (b, {e.hash: e for e in b.entradas})
            except (KeyError, ValueError):
                self.b[k] = None
        return self.b[k]

    def tex(self, x, lado=None):
        """-> uint8 (h,w,4), alfa 255 quando o formato não tem. lado: usa o mipmap que já tem esse tamanho (para cor média de efeito)."""
        k = (x if isinstance(x, int) else x.lower(), lado)
        if k not in self.t:
            grandes = [q for q in self.t if q[1] is None]
            if lado is None and len(grandes) > 9:              # textura inteira pesa 16 MB: só as últimas ficam
                del self.t[grandes[0]]
            self.t[k] = _abrir_tex(self.bytes(k[0]), lado)
        return self.t[k]


class DoProjeto(DoJogo):
    """Um projeto nosso: primeiro o pacote construído, depois o original extraído, depois o WAD instalado."""

    def __init__(self, proj):
        from ..estudo import campeoes
        super().__init__(campeoes()[proj.wad.lower()])
        self.onde = {}
        for raiz in (proj.original, proj.pacote):
            for p in raiz.rglob('*'):
                if p.is_file() and p.suffix != '.png':
                    self.onde[fm.hash_caminho(p.relative_to(raiz).as_posix().lower())] = p

    def bytes(self, x):
        p = self.onde.get(x if isinstance(x, int) else fm.hash_caminho(x.lower()))
        return p.read_bytes() if p else super().bytes(x)

    def tem(self, x):
        return (x if isinstance(x, int) else fm.hash_caminho(x.lower())) in self.onde or super().tem(x)


def _abrir_tex(d, lado=None):
    if d[:4] == b'DDS ':
        import io
        a = np.asarray(Image.open(io.BytesIO(d)).convert('RGBA'))
    else:
        w, h, cod, mips = int.from_bytes(d[4:6], 'little'), int.from_bytes(d[6:8], 'little'), d[9], d[11] & 1
        tam = {10: lambda a, b: -(-a // 4) * -(-b // 4) * 8, 11: lambda a, b: -(-a // 4) * -(-b // 4) * 8, 12: lambda a, b: -(-a // 4) * -(-b // 4) * 16, 20: lambda a, b: a * b * 4}.get(cod)
        if lado and mips and tam:
            k = max(0, math.ceil(math.log2(max(w, h) / lado)))
            if k:                                              # os mipmaps vêm do menor para o maior: o nível k está logo depois dos menores que ele
                n = lambda i: (max(1, w >> i), max(1, h >> i))
                i = 12 + sum(tam(*n(j)) for j in range(k + 1, int(math.log2(max(w, h))) + 1))
                w, h = n(k)
                d = d[:4] + w.to_bytes(2, 'little') + h.to_bytes(2, 'little') + d[8:11] + bytes([d[11] & ~1]) + d[i:i + tam(w, h)]
        w, h, cod, d = fm.nu.tex_ler(d)
        a = np.frombuffer(d, np.uint8).reshape(h, w, 4)
        if cod in (10, 11):
            a = np.dstack([a[..., :3], np.full((h, w), 255, np.uint8)])
    return a


def _reduz(a, k):
    """Média por blocos k×k."""
    if k == 1:
        return a
    h, w = a.shape[0] // k * k, a.shape[1] // k * k
    return a[:h, :w].reshape(h // k, k, w // k, k, -1).mean((1, 3), dtype=np.float32)


def _amostra(t, uv):
    """Bilinear, com a textura repetindo."""
    h, w = t.shape[:2]
    x, y = uv[:, 0] * w - .5, uv[:, 1] * h - .5
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - i)[:, None], (y - j)[:, None]
    r = (t[j % h, i % w] * (1 - fx) + t[j % h, (i + 1) % w] * fx) * (1 - fy) + (t[(j + 1) % h, i % w] * (1 - fx) + t[(j + 1) % h, (i + 1) % w] * fx) * fy
    return r / 255


# ------------------------------------------------------------------ o que o BIN da skin manda
def _tem(x, padrao):
    return any(re.search(padrao, n, re.I) for n in x)


class Ficha:
    """BIN de uma skin e os ligados: malha, texturas por submesh, o que nasce escondido, materiais, formas e efeitos."""

    def __init__(self, f, ch, skin, bin_=None):
        self.f, self.ch, self.skin = f, ch, skin
        b = f.bin(bin_ or f'data/characters/{ch}/skins/skin{skin}.bin')
        if b is None:
            raise ValueError('BIN da skin ausente ou ilegível')
        self.b, self.i = b
        self.e = next(e for e in self.b.entradas if e.classe == H('SkinCharacterDataProperties'))
        self.m = campo(self.e, 'skinMeshProperties')
        self.links = [l.lower() for l in self.b.links]
        self.mats = {}

    def acha(self, h):
        """Entrada pelo hash: no BIN da skin, depois nos ligados."""
        if not h:
            return None
        for l in (None, *self.links):
            b = self.i if l is None else (self.f.bin(l) or (0, {}))[1]
            if h in b:
                return b[h]
        return None

    def material(self, h):
        """-> dict(cor: texturas de cor, a melhor primeiro; parâmetros e chaves ligadas que o desenho aqui NÃO simula)"""
        if h not in self.mats:
            x = self.acha(h)
            if x is None:
                self.mats[h] = None
            else:
                S = {valor(q, 'TextureName') or '': valor(q, 'texturePath') for q in valor(x, 'samplerValues') or []}
                # com Main_Texture, a pintura é ela e a Diffuse vira máscara ou camada que rola (Ahri 85)
                cor = list(dict.fromkeys(v for p in (r'^main_?tex', r'^diffuse_?(texture|color)$', r'^diffuse_texture_primary$|^diff_tex$|^diffuse_sword', r'^diffuse(?!.*(mask|2))') for n, v in S.items() if v and re.search(p, n, re.I)))
                on = [valor(q, 'name') or '' for q in valor(x, 'switches') or [] if valor(q, 'on', True)]
                par = [valor(q, 'name') or '' for q in valor(x, 'paramValues') or [] if any(valor(q, 'value') or [])]
                tudo = [*S, *on, *par]
                self.mats[h] = dict(cor=cor, corte=_tem(on, 'ALPHA_?(CLIP|TEST)|^(USE_)?(MAINTEX_?|DIFFUSE_?(TEX_)?|TEX_)?ALPHA(_ON)?$'), fresnel=_tem(tudo, 'fresnel|rim'), emissivo=_tem(tudo, 'emissi|bloom|glow'), rola=_tem(tudo, 'scroll|pann|flow'),
                                    matcap=_tem(tudo, 'matcap'), animado=campo(x, 'dynamicMaterial') is not None)
        return self.mats[h]

    def aspecto(self, m=None, por_cima=()):
        """m: skinMeshProperties (a de uma forma pode trocar só uma parte). -> dict da malha, com o que faltar vindo da skin"""
        pega = lambda n: (valor(m, n) if m is not None else None) or valor(self.m, n)
        ov = {}
        troca_malha = m is not None and valor(m, 'simpleSkin')
        for z in ([] if troca_malha else [self.m]) + ([m] if m is not None else []):
            for o in valor(z, 'materialOverride') or []:
                if valor(o, 'submesh'):
                    ov[valor(o, 'submesh').lower()] = (valor(o, 'texture'), valor(o, 'Material'))
        base = valor(m, 'Material') if troca_malha else pega('Material')
        return dict(skn=pega('simpleSkin'), skl=pega('skeleton'), tex=pega('texture'), mat=base, ov=ov, escala=pega('skinScale') or 1.)

    def cor_de(self, a, sub):
        """(texturas de cor possíveis, material) de uma submesh. Material de peça sem textura de cor (vidro, tela, efeito) -> ([], material): pintar com a textura do corpo inventaria uma cor."""
        t, m = a['ov'].get(sub.lower(), (None, None))
        base = [a['tex']] if a['tex'] else []
        if t:
            return [t], None
        m = m or a['mat']
        x = self.material(m) if m else None
        if not x:
            return base, None
        return x['cor'] + (base if m == a['mat'] else []), x

    def esconde(self):
        return {H(x) for x in re.split(r'[,\s]+', valor(self.m, 'initialSubmeshToHide') or '') if x}

    def grafo(self):
        """{hash do clipe: clipe}, do grafo que o BIN aponta."""
        g = self.acha(valor(campo(self.e, 'SkinAnimationProperties'), 'AnimationGraphData'))
        return dict(valor(g, 'mClipDataMap') or []) if g is not None else {}

    def resolver(self):
        """{chave do efeito: hash do sistema} que a skin usa."""
        r = self.acha(valor(self.e, 'mResourceResolver'))
        return dict(valor(r, 'resourceMap') or []) if r is not None else {}

    def formas(self, C):
        """Estados que trocam o corpo: [(nome, origem, mostra, esconde, skinMeshProperties ou None, resolver ou None)].

        gear = nível ou forma guardado no BIN (mGearSkinUpgrades); condicao = PersistentEffectConditions que mostra/esconde peça; clipe = parado ou corrida em que o evento troca a peça.
        """
        r = []
        for i, h in enumerate(valor(campo(self.e, 'SkinUpgradeData') or fm.Entrada(0, 0, []), 'mGearSkinUpgrades') or []):
            g = campo(self.acha(h) or fm.Entrada(0, 0, []), 'mGearData')
            if g is not None:
                v = campo(g, 'mVFXResourceResolver')
                r.append((f'nivel{i + 1}', 'gear', set(map(_h, valor(g, 'mCharacterSubmeshesToShow') or [])), set(map(_h, valor(g, 'mCharacterSubmeshesToHide') or [])), campo(g, 'skinMeshProperties'), dict(valor(v, 'resourceMap') or []) if v is not None else None))
        for i, c in enumerate(valor(self.e, 'PersistentEffectConditions') or []):
            a, b = (set(map(_h, valor(c, k) or [])) for k in ('SubmeshesToShow', 'SubmeshesToHide'))
            if a | b:
                r.append((f'condicao{i + 1}', 'condicao', a, b, None, None))
        from ..estudo import nome
        cat = {x['clipe']: x['categoria'] for x in banco.consultar('SELECT c.clipe, c.categoria FROM clipes c JOIN skins s ON s.grafo = c.grafo WHERE s.ch = ? AND s.skin = ?', self.ch, self.skin)}
        for h, c in C.items():
            ev = [e for _, e in valor(c, 'mEventDataMap') or [] if e.classe == H('SubmeshVisibilityEventData') and (valor(e, 'mStartFrame') or 0) <= 1]
            if ev and cat.get(nome(h)) in ('parado', 'corre', 'anda'):
                r.append((f'clipe_{nome(h)}'.lower(), 'clipe', {x for e in ev for x in valor(e, 'mShowSubmeshList') or []}, {x for e in ev for x in valor(e, 'mHideSubmeshList') or []}, None, None))
        return r


    def comeco(self, formas):
        """(mostra, esconde) do nível 1, quando o BIN deixa todas as formas ligadas ao mesmo tempo e é o nível 1 que esconde as que sobram (Tristana 80, Thresh 17, Ashe 17): sem isso o corpo sai com as formas sobrepostas."""
        g = [(m, s) for _, o, m, s, malha, _ in formas if o == 'gear' and not (malha is not None and valor(malha, 'simpleSkin'))]
        if not g or formas[0][0] != 'nivel1' or (formas[0][4] is not None and valor(formas[0][4], 'simpleSkin')):
            return set(), set()
        tem = {H(s[0]) for s in ler_malha(self.f.arq(valor(self.m, 'simpleSkin')))['subs']}
        ini = tem - self.esconde()
        ver = [{h for h in tem if h in m or (h in ini and h not in s)} for m, s in g]
        so_tira = lambda v: v < ini
        if so_tira(ver[0]) or any(so_tira(v) and v & (ini - ver[0]) and ini - v - (ini - ver[0]) for v in ver[1:]) and ini - ver[0]:
            return g[0]
        return set(), set()


def _h(x):
    return H(x) if isinstance(x, str) else x


# ------------------------------------------------------------------ malha posta em pose e desenhada
def regioes(E):
    """Região do corpo de cada osso: a do ancestral conhecido mais próximo. Cabelo e chapéu contam como cabeça; cauda, asa e saia soltas do tronco são 'solta'."""
    from ..qualidade import partes
    p = {k: i for k, i in partes(E).items() if i is not None}
    dono = {i: {'cabeca': 0, 'quadril': 1, 'peito': 1, 'cotE': 2, 'maoE': 2, 'cotD': 2, 'maoD': 2}.get(k, 3) for k, i in p.items()}
    for a, m in (('cotE', 2), ('cotD', 2), ('joeE', 3), ('joeD', 3)):              # braço e coxa: o osso logo acima da junta
        q = int(E.pai[p[a]]) if a in p else -1
        if q >= 0:
            dono.setdefault(q, m)
    from ..estudo import correntes
    try:
        soltos = {c[0] for c, _ in correntes(E)}
    except (ValueError, IndexError):
        soltos = set()
    r = np.ones(len(E), int)
    for i in E.ordem:
        q = int(E.pai[i])
        r[i] = dono[i] if i in dono else 4 if re.search(r'(?i)weapon|sword|blade|axe|gun|staff|shield|bow|spear|hammer', E.nomes[i]) else r[q] if q >= 0 and r[q] != 1 else 5 if i in soltos else r[q] if q >= 0 else 1
    return r


def parado(f, a, C):
    """Pose parada de pé, e o clipe dela. -> dict(E, X: matrizes de skinning ou None, nome, clipe, quadro)

    O nome não basta: o Idle1 da Ahri começa numa pirueta. Vale o primeiro quadro em que a cabeça está acima da bacia como no repouso e o peito não olha para o chão, para o céu nem para trás.
    """
    from ..estudo import arquivo_do, folhas
    from ..qualidade import partes
    k = str(a['skl']), id(C)
    if k in f.poses:
        return f.poses[k]
    E = Esqueleto(f.arq(a['skl']))
    p = partes(E)
    cab, bac, pei = p['cabeca'], p['quadril'], p['peito']
    altura = E.bind[cab, 2, 3] - E.bind[bac, 2, 3] if None not in (cab, bac) else 0
    melhor, vistos = (-9, dict(E=E, X=None, nome='repouso', clipe=None, quadro=0)), set()
    for nome in ('Idle1_Base', 'Idle_Base', 'Idle1', 'Idle', 'Idle01', 'Idle_01', 'Idle2', 'Idle3', 'Idle1_Loop', 'Idle_Loop'):
        for c in folhas(C, H(nome))[:4]:
            arq = arquivo_do(c)
            if arq in vistos:
                continue
            vistos.add(arq)
            try:
                T, R, S, _, _ = fm.ler_anm(f.arq(arq), E.sk)
            except (KeyError, ValueError, IndexError):
                continue
            q = sorted({0, len(T) // 3, 2 * len(T) // 3})
            X = E.fk(T[q], R[q], S[q]) @ E.inv
            for i, x in zip(q, X):
                nota = 1.
                if altura > .05:
                    B = x @ E.bind
                    nota = min((B[cab, 2, 3] - B[bac, 2, 3]) / altura / .75, 1)
                    if pei is not None:
                        g = x[pei, :3, :3] @ [0, -1, 0]
                        g /= max(np.linalg.norm(g), 1e-6)
                        nota = min(nota, (1 - abs(g[2])) / .35, 1 if g[1] < .4 else .5)       # de lado pode (há quem pare assim); de costas ou deitado, não
                if np.isfinite(x).all() and nota > melhor[0] + 1e-6:
                    melhor = nota, dict(E=E, X=x, nome=f'{nome}:{i}', clipe=c, quadro=i)
                if melhor[0] >= 1:
                    break
            if melhor[0] >= 1:
                break
        if melhor[0] >= 1:
            break
    r = melhor[1]                                              # bicho deitado ou voando (Anivia, Skarner) não passa no critério: fica o melhor quadro parado, não o repouso
    f.poses[k] = r | dict(C=C)                                 # guarda C: o id só vale enquanto ele existe
    return r


def ler_malha(caminho):
    """SKN conferido: nenhum triângulo pode sair da própria submesh. `b` = influência de cada vértice, em inteiro."""
    d = fm.ler_skn(caminho)
    d['b'], i = d['v']['b'].astype(int), d['idx'].astype(int)
    for nome, v0, nv, i0, ni in d['subs']:
        q = i[i0:i0 + ni]
        if ni and (q.min() < v0 or q.max() >= v0 + nv):
            raise ValueError(f'triângulo de {nome} aponta para fora da submesh')
    d['idx'] = i
    return d


class Corpo:
    """Malha com as submeshes visíveis, em pose, com pontos espalhados pela área, quanto cada ponto está exposto e os fragmentos do desenho."""

    def __init__(self, f, a, visivel, pose, pontos=20000, inclina=INCLINA, *, resolucao=SUPER):
        self.inclina = inclina                                 # 0 = na altura do personagem; a do jogo é 56 graus
        d = ler_malha(f.arq(a['skn']))
        self.subs = [s[0] for s in d['subs']]
        ver = [k for k, s in enumerate(d['subs']) if s[4] >= 3 and visivel(H(s[0]))]
        if not ver:
            raise ValueError('nenhuma submesh visível')
        self.F = np.concatenate([d['idx'][s[3]:s[3] + s[4] // 3 * 3].reshape(-1, 3)[:, [0, 2, 1]].astype(int) for k, s in enumerate(d['subs']) if k in ver])
        self.M = np.concatenate([np.full(s[4] // 3, k) for k, s in enumerate(d['subs']) if k in ver])
        v = d['v']
        self.E = pose['E']
        pos, n = para_interno(v['p']), dir_interno(v['n'])
        w = v['w'].astype(float)
        ossos = np.where(w > 0, self.E.infl[np.minimum(d['b'], len(self.E.infl) - 1)], 0)
        self.bind, self.uv = pos, v['uv'].astype(float)
        self.V, self.N, self.pose = self._pose(pose, pos, n, ossos, w)
        self.reg = regioes(self.E)[ossos[np.arange(len(w)), w.argmax(1)]][self.F[:, 0]]
        u = self.V[np.unique(self.F)]
        self.pe, self.alt = float(u[:, 2].min()), float(np.ptp(u[:, 2]))
        self._espalha(pontos)
        self._fragmentos(resolucao)

    def _pose(self, pose, pos, n, ossos, w):
        if pose['X'] is not None:
            us = np.unique(self.F)
            p = deformar(pos, ossos, w, pose['X'])
            m = deformar(pos + n * .01, ossos, w, pose['X']) - p
            if np.isfinite(p).all() and np.ptp(p[us], 0).max() < 4 * np.ptp(pos[us], 0).max():
                return p.astype(float), m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9), pose['nome']
        return pos, n, 'repouso'

    def _espalha(self, n):
        F, V = self.F, self.V
        A = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) / 2
        self.area = A
        t = np.searchsorted(np.cumsum(A) / A.sum(), (np.arange(n) + .5) / n).clip(0, len(F) - 1)
        u = np.sort(np.random.default_rng(3).random((n, 2)), axis=1)
        b = np.stack([u[:, 0], u[:, 1] - u[:, 0], 1 - u[:, 1]], -1)
        mix = lambda x: np.einsum('nkc,nk->nc', x[F[t]], b)
        self.t, self.p, self.puv = t, mix(V), mix(self.uv)
        m = mix(self.N)
        self.pn = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
        # exposição: de quantas direções do céu e dos lados o ponto é visto (mapa de profundidade dos próprios pontos, 26 direções). É uma aproximação da oclusão ambiente.
        i = np.arange(26) + .5
        z, g = 1 - 1.25 * i / 26, np.pi * (1 + 5 ** .5) * i                                              # um pouco abaixo do horizonte também
        D = np.stack([np.cos(g) * np.sqrt(1 - z * z), np.sin(g) * np.sqrt(1 - z * z), z], -1)
        s, visto, luz, cheio = max(np.ptp(self.p, 0).max(), 1e-6) / 90, np.zeros(n, int), np.zeros(n), np.zeros(n)
        for d in D:
            x = np.cross(d, [0, 0, 1.] if abs(d[2]) < .9 else [1., 0, 0])
            x /= np.linalg.norm(x)
            q = np.stack([self.p @ x, self.p @ np.cross(d, x)], -1) / s
            q = np.floor(q - q.min(0)).astype(int) + 1
            L, z = q.max() + 2, self.p @ d
            Z = np.full(L * L, -np.inf)
            np.maximum.at(Z, q[:, 0] * L + q[:, 1], z)
            livre = z > Z[q[:, 0] * L + q[:, 1]] - 2.5 * s
            c = np.clip(self.pn @ d, 0, 1)
            visto += livre & (c > .05)
            luz += livre * c
            cheio += c
        self.exposto, self.peso = luz / np.maximum(cheio, 1e-6), (visto > 0).astype(float)
        self.peso[cheio < 1e-6] = 0

    def _fragmentos(self, resolucao=SUPER):
        """Todo pixel que cada triângulo cobre, na inclinação da câmera e SUPER px de altura, com profundidade; só as faces viradas para a câmera (o jogo não desenha o avesso)."""
        c, s = np.cos(self.inclina), np.sin(self.inclina)
        x, y, z = self.V[:, 0], -(self.V[:, 2] * c + self.V[:, 1] * s), self.V @ [0, -c, s]
        us = np.unique(self.F)
        k = resolucao / np.ptp(y[us])
        k = min(k, 4 * resolucao / np.ptp(x[us]))
        X, Y = (x - x[us].min()) * k + 8, (y - y[us].min()) * k + 8
        self.px_por_m, self.origem = k, (x[us].min() - 8 / k, y[us].min() - 8 / k)     # origem: onde fica o canto do desenho, em metros da tela
        self.larg, self.altu = (int(np.ceil((np.ptp(c[us]) * k + 16) / 60)) * 60 for c in (x, y))
        F = self.F
        P = np.stack([X[F], Y[F]], -1)
        d = (P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1]) - (P[:, 2, 0] - P[:, 0, 0]) * (P[:, 1, 1] - P[:, 0, 1])
        bons = np.flatnonzero(d < -1e-6)                       # tela com y para baixo: de frente = sentido horário
        lo, hi = np.ceil(P[bons].min(1) - .5).astype(int), np.floor(P[bons].max(1) - .5).astype(int)
        n = np.maximum(hi - lo + 1, 0)
        c = n[:, 0] * n[:, 1]
        r = []
        for q in np.array_split(np.arange(len(bons)), max(1, int(c.sum() // 4_000_000) + 1)):
            t = np.repeat(q, c[q])
            if not len(t):
                continue
            i = np.arange(len(t)) - np.repeat(np.cumsum(c[q]) - c[q], c[q])
            a, b = lo[t, 0] + i % n[t, 0], lo[t, 1] + i // n[t, 0]
            T = bons[t]
            u, v, o, D = P[T, 1], P[T, 2], P[T, 0], d[T]
            fx, fy = a + .5, b + .5
            b1 = ((fx - o[:, 0]) * (v[:, 1] - o[:, 1]) - (v[:, 0] - o[:, 0]) * (fy - o[:, 1])) / D
            b2 = ((u[:, 0] - o[:, 0]) * (fy - o[:, 1]) - (fx - o[:, 0]) * (u[:, 1] - o[:, 1])) / D
            ok = (b1 >= 0) & (b2 >= 0) & (b1 + b2 <= 1)
            r.append((b[ok] * self.larg + a[ok], T[ok], np.float32(b1[ok]), np.float32(b2[ok])))
        if not r or not sum(len(x[0]) for x in r):
            raise ValueError('nada virado para a câmera')
        self.fp, self.ft, b1, b2 = (np.concatenate(x) for x in zip(*r))
        G = F[self.ft]
        self.fuv = self.uv[G[:, 0]] * (1 - b1 - b2)[:, None] + self.uv[G[:, 1]] * b1[:, None] + self.uv[G[:, 2]] * b2[:, None]
        fz = z[G[:, 0]] * (1 - b1 - b2) + z[G[:, 1]] * b1 + z[G[:, 2]] * b2
        o = np.lexsort((fz, self.fp))                          # por pixel, do fundo para a frente
        self.fp, self.ft, self.fuv = self.fp[o], self.ft[o], self.fuv[o]


def _blur(a, m, s):
    """Gaussiana só com o que está dentro da máscara."""
    r = int(3 * s)
    k = np.exp(-.5 * (np.arange(-r, r + 1) / s) ** 2)
    f = lambda x: np.apply_along_axis(np.convolve, 1, np.apply_along_axis(np.convolve, 0, x, k, 'same'), k, 'same')
    return f(a * m) / np.maximum(f(m.astype(float)), 1e-6)


_LUZ = np.float32(linear(np.arange(256) / 255)[:, None] * _XYZ[1] / _BRANCO[1])


def _faixas(t, niveis=6):
    """Energia de L* por oitava da textura: [mapa do quadrado do que se perde ao reduzir pela metade], do detalhe miúdo ao grande."""
    Y = _LUZ[t[..., 0], 0] + _LUZ[t[..., 1], 1] + _LUZ[t[..., 2], 2]
    L, r = np.where(Y > .008856, 116 * np.cbrt(Y) - 16, 903.3 * Y)[..., None], []
    for _ in range(niveis):
        if min(L.shape[:2]) < 8:
            break
        m = _reduz(L, 2)
        h, w = m.shape[0] * 2, m.shape[1] * 2
        q = L[:h, :w, 0].reshape(h // 2, 2, w // 2, 2) - m[:, None, :, None, 0]
        r.append((q * q).mean((1, 3)))
        L = m
    return r


def _em_mapa(m, uv):
    return m[np.floor(uv[:, 1] % 1 * m.shape[0]).astype(int) % m.shape[0], np.floor(uv[:, 0] % 1 * m.shape[1]).astype(int) % m.shape[1]]


_DADOS = re.compile(rb'assets/characters/\S*/(?!\w*skin\d+_masks?_tx_cm)\w*(?:mask|channelpack|materialpack|noisescroll|scrolltex|mane_scroll|cape_smoke)\w*\.(?:tex|dds)$')


@lru_cache
def de_dados():
    """Hashes das texturas que guardam dados nos canais (máscara, rolagem, pacote de máscaras) e não pintura: verde e magenta puros que ninguém vê no jogo (cabelo da Diana 47). Pelo nome no dicionário; `skinNN_mask_tx_cm` fica, é a pintura de uma máscara de vestir.
    Ler o dicionário de 235 MB leva 5 s, a cada processo que mede cor: a lista fica ao lado dele e só se refaz quando ele ou a regra muda."""
    from ..projeto import hashes
    p = hashes(baixar=False)
    if not p.exists():
        return frozenset()
    s, guarda = p.stat(), p.with_name('texturas_de_dados.json')
    marca = [s.st_mtime_ns, s.st_size, _DADOS.pattern.decode()]
    try:
        x = json.loads(guarda.read_text())
        if x['marca'] == marca:
            return frozenset(map(int, x['lista']))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    with open(p, 'rb') as a:
        lista = sorted(int(x[:16], 16) for x in a if (b'mask' in x or b'scroll' in x or b'pack' in x or b'smoke' in x) and _DADOS.match(x[17:].rstrip()))
    novo = guarda.with_name(f'.{guarda.name}.{os.getpid()}')
    try:
        novo.write_text(json.dumps(dict(marca=marca, lista=lista)))
        novo.replace(guarda)
    except OSError:
        pass                                                       # pasta só de leitura: a próxima lê o dicionário de novo
    return frozenset(lista)


def desenhar(f, ficha, a, K):
    """Pinta os fragmentos com a textura de cada submesh: triângulos cheios, profundidade por pixel, alfa cortado, silhueta inteira na caixa. -> dict"""
    r, falta = {}, []
    ks = np.unique(K.M)
    T, mat, corte = {}, {}, {}
    for k in ks:
        t, m = ficha.cor_de(a, K.subs[k])
        mat[k] = m
        T[k], motivo = None, 'material sem textura de cor'
        for z in t:
            if (z if isinstance(z, int) else fm.hash_caminho(z.lower())) in de_dados():
                motivo = 'máscara de canais (a cor vem do shader)'
                continue
            try:
                x = f.tex(z)
            except (KeyError, ValueError) as e:
                motivo = f'{type(e).__name__} {str(e)[:50]}'
                continue
            y = x[::4, ::4, :3].reshape(-1, 3).astype(int)
            if np.ptp(y, 0).max() < 4 and not 5 < y.mean() < 250:
                motivo = 'textura lisa preta ou branca (a cor vem do shader)'
                continue
            T[k], motivo = x, None
            break
        if motivo:
            falta.append(f'{K.subs[k]}: {motivo}')
        if T[k] is not None:
            corte[k] = (m is None or m['corte']) and bool((T[k][::4, ::4, 3] < 77).any())
    if all(t is None for t in T.values()):
        raise ValueError('nenhuma textura de cor lida; ' + '; '.join(falta))
    texel = {}
    for k in ks:
        if T[k] is None:
            continue
        tri = K.M == k
        U = K.uv[K.F[tri]]
        p1, p2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
        au = np.abs(p1[:, 0] * p2[:, 1] - p1[:, 1] * p2[:, 0]).sum() / 2 * T[k].shape[0] * T[k].shape[1]
        texel[k] = math.sqrt(max(au, 0) / max(K.area[tri].sum() * 1e4, 1e-6))                    # metros -> cm
    fk = K.M[K.ft]
    fc, fa = np.zeros((len(fk), 3), np.float32), np.zeros(len(fk), bool)
    k_px = K.px_por_m / 100                                                                       # px do desenho por cm
    for k in ks:
        if T[k] is None:
            continue
        s, t = fk == k, T[k]
        x = max(1, 2 ** int(np.clip(round(math.log2(max(texel[k] / k_px, 1e-6))), 0, 4)))        # o mipmap que o jogo escolheria para este tamanho
        z = _amostra(_reduz(t, x) if x > 1 and min(t.shape[:2]) >= 4 * x else t, K.fuv[s])
        fc[s], fa[s] = z[:, :3], (z[:, 3] >= .3) if corte[k] else True
    fp, fc2, ft = K.fp[fa], fc[fa], K.ft[fa]
    fim = np.r_[fp[1:] != fp[:-1], True]                                                          # o da frente; peça sem textura não tapa nem pinta
    um = np.r_[K.fp[1:] != K.fp[:-1], True]
    r['px_sem_textura'] = float(np.isin(fk[um], [k for k in ks if T[k] is None]).mean())
    im = np.zeros((K.altu * K.larg, 4), np.float32)
    im[fp[fim], :3], im[fp[fim], 3] = fc2[fim], 1
    reg = np.full(K.altu * K.larg, -1)
    reg[fp[fim]] = K.reg[ft[fim]]
    im, reg = im.reshape(K.altu, K.larg, 4), reg.reshape(K.altu, K.larg)
    # prova do desenho: branco e preto puros costumam ser textura errada; tocar a borda é figura cortada; furo é pixel vazio cercado de cheios
    ch, z = im[..., 3] > 0, im[..., :3] * 255
    r['px_branco'], r['px_preto'] = float((z.min(-1) > 250)[ch].mean()), float((z.max(-1) < 4)[ch].mean())
    r['px_borda'] = float((ch[0].sum() + ch[-1].sum() + ch[:, 0].sum() + ch[:, -1].sum()) / ch.sum())
    r['px_furos'] = float((~ch & np.roll(ch, 1, 0) & np.roll(ch, -1, 0) & np.roll(ch, 1, 1) & np.roll(ch, -1, 1)).sum() / ch.sum())
    return dict(r=r, falta=falta, ks=ks, T=T, mat=mat, corte=corte, texel=texel, im=im, reg=reg)


DESENHO, PEDACO = 4., 8.                                       # cm: o maior traço que conta como desenho (3 px no jogo em 1080p) e o pedaço de pele em que ele é somado


def desenho_local(K, T, texel, fino, w):
    """Quanto a pintura desenha em volta de cada ponto da pele: dL (raiz da energia) dos traços de até DESENHO cm, somados num pedaço de PEDACO cm.
    Em cm, e não em texels: textura grande e borrada não passa por nítida."""
    sub = K.M[K.t]
    e, casa = np.zeros(len(sub)), np.zeros((len(sub), 3), int)
    for k, t in T.items():
        s = sub == k
        if t is None or not s.any() or not texel[k]:
            continue
        e[s] = fino[s] @ np.clip(math.log2(DESENHO * texel[k]) - 1 - np.arange(fino.shape[1]), 0, 1)       # só as oitavas que cabem em DESENHO cm
        n = np.ceil(np.array(t.shape[1::-1]) / (texel[k] * PEDACO))
        casa[s] = np.c_[np.full(s.sum(), k + 1), np.floor(K.puv[s] % 1 * n)]
    casa = np.unique(casa, axis=0, return_inverse=True)[1].ravel()
    return np.sqrt((np.bincount(casa, w * e) / np.maximum(np.bincount(casa, w), 1e-12))[casa])


def medir_corpo(f, ficha, a, K, chao):
    """K: Corpo. -> medidas"""
    d = desenhar(f, ficha, a, K)
    r, falta, ks, T, mat, corte, texel, im, reg = (d[k] for k in ('r', 'falta', 'ks', 'T', 'mat', 'corte', 'texel', 'im', 'reg'))
    # --- textura, pela área da malha
    n = len(K.t)
    sub = K.M[K.t]
    c, al = np.zeros((n, 3)), np.zeros(n)
    fino = np.zeros((n, 6))
    for k in ks:
        if T[k] is None:
            continue
        s = sub == k
        x = _amostra(T[k], K.puv[s])
        c[s], al[s] = x[:, :3], np.where(x[:, 3] < .3, 0, 1) if corte[k] else 1
        for i, q in enumerate(_faixas(T[k])):
            fino[s, i] = _em_mapa(q, K.puv[s])
    w0, w = K.peso, K.peso * al
    if w.sum() < 50:
        raise ValueError('textura toda transparente')
    r['sem_textura'] = float(sum(w0[sub == k].sum() for k in ks if T[k] is None) / max(w0.sum(), 1e-9))              # fração da área visível; fica fora de todas as contas
    r['escondida_pct'] = 100 * float(1 - K.peso.mean())
    g = w > 0
    r.update(resumo(c[g], w[g], 'tex'))
    L = lab(c)[:, 0]
    # submeshes e materiais
    S = [(k, float(w[sub == k].sum() / w.sum())) for k in ks if T[k] is not None and w[sub == k].sum() > 0]
    medio = {k: lab(np.average(c[sub == k], axis=0, weights=w[sub == k])) for k, _ in S}
    r['submeshes'] = [dict(nome=K.subs[k], pct=round(100 * p, 1), texels_cm=round(texel[k], 2), hex=hexa(np.average(c[sub == k], axis=0, weights=w[sub == k]))) for k, p in S]
    r['n_submeshes'] = len(S)
    grande = [k for k, p in S if p > .02]
    if len(grande) > 1:
        D = ciede2000(np.array([medio[k] for k in grande])[:, None], np.array([medio[k] for k in grande])[None])[np.triu_indices(len(grande), 1)]
        r['subs_dE'], r['subs_dE_max'] = float(D.mean()), float(D.max())
    dono = collections.defaultdict(list)
    for k, p in S:
        dono[id(T[k])].append(k)
    gm = [np.isin(sub, q) for q in dono.values() if sum(p for k, p in S if k in q) > .02]
    r['n_texturas'] = len(dono)
    if len(gm) > 1:
        X = np.array([lab(np.average(c[q], axis=0, weights=w[q])) for q in gm])
        r['materiais_dE'] = float(ciede2000(X[:, None], X[None])[np.triu_indices(len(gm), 1)].mean())
    # detalhe da textura e texels
    e = (fino * w[:, None]).sum(0) / w.sum()
    e = e / max(e.sum(), 1e-9)
    r['tex_detalhe_dL'] = float(math.sqrt((fino * w[:, None]).sum() / w.sum()))
    r['tex_fino_pct'] = 100 * float(e[:2].sum())                                                  # desenhos de 2 a 8 texels
    r['tex_oitavas'] = [round(100 * float(x), 1) for x in e]
    dens = np.array([texel.get(k, 0) for k in sub])
    r['texels_cm'] = float(quantis(dens[g], w[g], (50,))[0])
    q = [texel[k] for k in grande if texel[k] > 0]
    r['texels_razao'] = float(max(q) / min(q)) if q else None
    per = 2 ** (np.arange(6) + 1.5)                                                               # período de cada oitava, em texels
    r['tex_periodo_cm'] = float(np.exp((e * np.log(per)).sum()) / max(r['texels_cm'], 1e-6))
    r['tex_periodo_corpo'] = 100 * r['tex_periodo_cm'] / (100 * K.alt)                            # % da altura
    # o desenho de cada parte: na média da skin, o emblema e os dentes escondem a perna lisa
    D, onde = desenho_local(K, T, texel, fino, w), K.reg[K.t]
    for i, parte in enumerate(REGIOES):
        s = g & (onde == i)
        r[f'desenho_{parte}'] = float(quantis(D[s], w[s], (50,))[0]) if w[s].sum() > .02 * w.sum() else None
    # luz e oclusão pintadas
    alto = (K.p[:, 2] - K.pe) / K.alt
    grupo = np.zeros(n, int)
    o = oklab(c)
    ang = np.where(np.hypot(o[:, 1], o[:, 2]) < .03, 0, 1 + (np.degrees(np.arctan2(o[:, 2], o[:, 1])) % 360 // 45).astype(int))
    grupo = np.unique(sub * 10 + ang, return_inverse=True)[1].ravel()                             # mesma peça e mesmo matiz: aproxima "mesmo material"
    m = np.bincount(grupo, w)
    resto = L - (np.bincount(grupo, w * L) / np.maximum(m, 1e-9))[grupo]
    for nome, y in (('', L), ('_mesma_cor', resto)):
        va = _media((alto - _media(alto, w)) ** 2, w)
        r['luz_vertical' + nome] = _media((alto - _media(alto, w)) * y, w) / max(va, 1e-9)       # quanto o L* sobe do pé à cabeça
        r['luz_normal_r' + nome] = _corr(y, K.pn[:, 2], w)
        r['oclusao_r' + nome] = _corr(y, K.exposto, w)
        lo, hi = quantis(K.exposto[g], w[g], (25, 75))
        r['oclusao_dL' + nome] = _media(y, w * (K.exposto >= hi)) - _media(y, w * (K.exposto <= lo))
    # --- o desenho nas três distâncias
    I = {}
    for h in DISTANCIAS:
        z = _reduz(im * np.concatenate([im[..., 3:]] * 3 + [np.ones_like(im[..., 3:])], -1), SUPER // h)
        I[h] = z[..., :3] / np.maximum(z[..., 3:], 1e-6), z[..., 3] > .5
    c1, m1 = I[150]
    if m1.sum() < 200:
        raise ValueError('quase nada aparece no desenho')
    r.update(resumo(c1[m1].astype(float), np.ones(m1.sum()), 'jogo'))
    r['jogo_L_alto_baixo'] = None
    L1 = lab(c1)[..., 0]
    ys, xs = np.nonzero(m1)
    y0, y1 = ys.min(), ys.max()
    rel = 1 - (ys - y0) / max(y1 - y0, 1)
    if (rel > .5).any() and (rel <= .5).any():
        r['jogo_L_alto_baixo'] = float(L1[m1][rel > .5].mean() - L1[m1][rel <= .5].mean())
    r['contraste_local'] = float(np.abs(L1 - _blur(L1, m1, 2.))[m1].mean())                       # a 2 px, no tamanho de 150 px
    viz = np.stack([np.roll(L1, d, x) for d, x in ((1, 0), (-1, 0), (1, 1), (-1, 1))])
    vm = np.stack([np.roll(m1, d, x) for d, x in ((1, 0), (-1, 0), (1, 1), (-1, 1))])
    dentro = m1 & vm.all(0)
    r['jogo_ruido'] = float(np.abs(L1 - viz.mean(0))[dentro].mean())
    # foco
    R1 = reg[2::4, 2::4][:m1.shape[0], :m1.shape[1]]
    C1 = oklch(c1)[..., 1]
    F_ = {}
    for nome, z in (('claro', L1), ('cor', C1)):
        topo = m1 & (z >= np.percentile(z[m1], 95))
        yy, xx = np.nonzero(topo)
        r[f'foco_{nome}_altura'] = float(np.mean(1 - (yy - y0) / max(y1 - y0, 1)))
        d = 50
        q = np.pad(topo, d).astype(float).cumsum(0).cumsum(1)
        r[f'foco_{nome}_junto'] = 100 * float((q[d:, d:] - q[:-d, d:] - q[d:, :-d] + q[:-d, :-d]).max() / topo.sum())      # % que cabe num quadrado de 1/3 da altura
        x = {}
        for i, a_ in enumerate(REGIOES):
            s = m1 & (R1 == i)
            if s.sum() > .01 * m1.sum():
                x[a_] = (float(topo[s].sum() / topo.sum()), float(s.sum() / m1.sum()))
        F_[nome] = {k: [round(100 * p, 1), round(p / max(q_, 1e-6), 2)] for k, (p, q_) in x.items()}
        for a_ in ('cabeca', 'tronco'):
            r[f'foco_{nome}_{a_}'] = F_[nome].get(a_, [None, None])[1]                            # vezes a mais que o esperado pela área
        r[f'foco_{nome}_regiao'] = max(F_[nome], key=lambda k: F_[nome][k][1]) if F_[nome] else None
    r['foco_regioes'] = F_                                                                        # {medida: {região: [% do foco, vezes o esperado]}}
    # silhueta e cenário
    borda = m1 & ~vm.all(0)
    r['silhueta_borda'] = float(borda.sum() / m1.sum())
    from ..percepcao import _casco
    r['silhueta_cheia'] = float(_casco(m1))
    P1 = r['jogo_paleta']
    X, p = _da_paleta(P1)
    for nome, G in chao.items():
        Y, q = _da_paleta(G['paleta'])
        r[f'{nome}_dE'] = float((ciede2000(X[:, None], Y[None]) * p[:, None] * q).sum())
        r[f'{nome}_dL'] = r['jogo_L50'] - G['L50']
        r[f'{nome}_dC'] = r['jogo_C50'] - G['C50']
        r[f'{nome}_recorte'] = 100 * float((np.abs(L1[borda][:, None] - Y[:, 0]) > 10) @ q @ np.ones(borda.sum()) / borda.sum())       # contorno a mais de 10 L* do chão
        r[f'{nome}_recorte_dE'] = float((ciede2000(lab(c1[borda])[:, None], Y[None]) @ q).mean())
    # três distâncias
    for h in DISTANCIAS:
        z, mm = I[h]
        z = z[mm].astype(float)
        r[f'px{h}_contraste'] = float(lab(z)[:, 0].std())
        r[f'px{h}_C50'] = float(np.median(oklch(z)[:, 1]))
        r[f'px{h}_dE'] = distancia(r['tex_paleta'], paleta(z, np.ones(len(z))))
    r['px40_resta'] = r['px40_contraste'] / max(r['tex_contraste'], 1e-6)
    r['dif_L50'], r['dif_C50'], r['dif_contraste'] = r['jogo_L50'] - r['tex_L50'], r['jogo_C50'] - r['tex_C50'], r['jogo_contraste'] - r['tex_contraste']
    r['dif_dE'] = distancia(r['tex_paleta'], P1)
    # o que o jogo soma e aqui não foi simulado
    ms = [x for x in mat.values() if x]
    r['mat_n'] = len({id(x) for x in ms})
    for q in ('fresnel', 'emissivo', 'rola', 'matcap', 'animado'):
        r['mat_' + q] = sum(x[q] for x in {id(x): x for x in ms}.values())
    m_ = ficha.m
    r['auto_brilho'] = valor(m_, 'selfIllumination')
    fr = [valor(m_, k) for k in ('fresnelColor', 'reflectionFresnelColor')]
    r['fresnel_no_bin'] = int(any(x and any(x[:3]) for x in fr) or bool(valor(m_, 'fresnel')))
    r['reflexo_no_bin'] = int(bool(valor(m_, 'reflectionMap')))
    r['emissivo_no_bin'] = int(bool(valor(m_, 'emissiveTexture')))
    r['trocas_no_bin'] = len(a['ov'])
    r.update(pose=K.pose, altura_cm=100 * K.alt, escala=float(a['escala']), triangulos=len(K.F), falta_textura='; '.join(falta) or None)
    return r


# ------------------------------------------------------------------ efeitos
def _cores_do_emissor(f, e):
    """-> (cores (n,3), pesos) do que o emissor desenha ao longo da vida, ou None. Cor = nascimento × curva × rampa × textura; peso = alfa × tamanho (e × brilho, se soma luz)."""
    from ..inventario import _val
    from ..previa_vfx import _em
    if valor(e, 'disabled') or campo(e, 'distortionDefinition') is not None:
        return None
    tex, u = valor(e, 'texture'), np.array([.08, .25, .45, .65, .85])
    tc, tw = np.ones((1, 3)), np.ones(1)
    if tex:
        nome = tex.lower() if isinstance(tex, str) else ''
        if re.search('distort|normal', nome):
            return None
        t = f.tex(tex, 32)
        t = _reduz(t, max(1, max(t.shape[:2]) // 8)) if min(t.shape[:2]) >= 8 else t
        t = t.reshape(-1, 4) / 255
        tc, tw = t[:, :3], t[:, 3] * t[:, :3].max(1).clip(.02)
        if tw.max() < 1e-3:
            return None
    pal = campo(e, 'paletteDefinition')
    pt = valor(pal, 'paletteTexture') if pal is not None and isinstance(pal.dado, list) else None
    if pt:                                                     # a textura vira índice de uma rampa de cores
        q = f.tex(pt, 64) / 255
        q = q[q.shape[0] // 2, :, :3]
        tc = q[(tc[:, 0] * (len(q) - 1)).round().astype(int)]
    nasce = _em(campo(e, 'birthColor'), .3, 4, [1, 1, 1, 1.])
    vida = np.array([_em(campo(e, 'Color'), x, 4, [1, 1, 1, 1.]) for x in u]) * nasce
    rt = valor(e, 'particleColorTexture')
    if rt and not re.search('default|white', rt.lower() if isinstance(rt, str) else ''):
        try:
            q = f.tex(rt, 64) / 255
            vida = vida * q[q.shape[0] // 2, (u * (q.shape[1] - 1)).astype(int)]
        except (KeyError, ValueError):
            pass
    c = (vida[:, None, :3] * tc[None]).reshape(-1, 3)
    w = (np.clip(vida[:, None, 3], 0, 1) * tw[None]).ravel()
    pico = c.max(1)
    if valor(e, 'blendMode') not in (1, 2, 3, 5):             # soma luz: escuro não aparece
        w = w * np.clip(pico, 0, 1)
    tam = np.abs(np.ravel(_val(e, 'birthScale0') or [50.])[:2]).max()
    w = w * float(np.clip(tam / 100, .1, 5))
    if w.sum() < 1e-4 or not np.isfinite(c).all():
        return None
    return np.clip(c / np.maximum(pico, 1)[:, None], 0, 1), w


def _efeito(f, s):
    """Um sistema de partículas -> ((cores, pesos somando 1) ou None, camadas lidas, camadas ilegíveis). Cada efeito vale igual: um de 60 camadas não manda na paleta."""
    c, w, falta = [], [], 0
    for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') if s is not None else ():
        for e in valor(s, k) or []:
            try:
                x = _cores_do_emissor(f, e)
            except (KeyError, ValueError, TypeError, IndexError, AttributeError):
                falta += 1
                continue
            if x:
                c.append(x[0])
                w.append(x[1])
    if not c:
        return None, 0, falta
    n, c, w = len(c), np.concatenate(c), np.concatenate(w)
    q, i = np.unique(np.round(c * 40).astype(int), axis=0, return_inverse=True)                   # junta cores iguais: menos conta depois
    i = i.ravel()
    m = np.bincount(i, w)
    g = m > 0
    return (np.stack([np.bincount(i, w * c[:, k])[g] / m[g] for k in range(3)], -1), m[g] / m.sum()), n, falta


def medir_efeitos(f, ficha, sistemas, r, proprios):
    """sistemas: hashes dos efeitos da skin; proprios: os que a base do campeão não usa. Enche r com vfx_*; tudo nulo se não há efeito próprio."""
    r.update(vfx_sistemas=len(sistemas), vfx_proprios=len(proprios))
    c, w, n, falta = [], [], 0, 0
    for h in sorted(proprios):
        if h not in f.ef:
            f.ef[h] = _efeito(f, ficha.acha(h))
        x, m, e = f.ef[h]
        n, falta = n + m, falta + e
        if x:
            c.append(x[0])
            w.append(x[1])
    r.update(vfx_emissores=n, vfx_ilegiveis=falta)
    if not c:
        return
    c, w = np.concatenate(c), np.concatenate(w)
    v = resumo(c, w, 'vfx')
    r.update({k: v[k] for k in ('vfx_L50', 'vfx_L95', 'vfx_C50', 'vfx_C90', 'vfx_h', 'vfx_h_junto', 'vfx_S50', 'vfx_V50', 'vfx_paleta', 'vfx_hex1', 'vfx_temperatura', 'vfx_molde', 'vfx_neutro')})
    P, Q = r['jogo_paleta'], v['vfx_paleta']
    (a, p), (b, q) = _da_paleta(P), _da_paleta(Q)
    D = ciede2000(b[:, None], a[None])
    r['vfx_dE'] = float((D * q[:, None] * p).sum())                                               # diferença típica entre uma cor do efeito e uma do corpo
    r['vfx_dE_perto'] = float((D.min(1) * q).sum())                                               # e até a cor do corpo mais parecida: baixo = o efeito repete a paleta
    r['vfx_dL'] = r['vfx_L50'] - r['jogo_L50']
    r['vfx_dC'] = r['vfx_C50'] - r['jogo_C50']
    r['vfx_dmatiz'] = float(abs((r['vfx_h'] - r['jogo_h'] + 180) % 360 - 180))
    d = next((x for x in P if x['papel'] == 'destaque'), None)
    if d:
        x = lab(de_hexa(d['hex']))
        r['vfx_dE_destaque'] = float((ciede2000(b, x) * q).sum())
        k = oklch(de_hexa(d['hex']))
        r['vfx_dmatiz_destaque'] = float(abs((r['vfx_h'] - k[2] + 180) % 360 - 180)) if k[1] > .03 else None


# ------------------------------------------------------------------ uma skin inteira
def chao_dos_mapas():
    """Paleta e valor do chão jogável, das texturas de cor dos mapas instalados (sem a luz assada do mapa)."""
    from ..projeto import hashes, pasta_do_jogo
    r = {}
    nomes = [l.rstrip('\n').split(' ', 1) for l in open(hashes(), encoding='utf8') if 'assets/maps/kitpieces/' in l]
    for k, (m, p) in CHAO.items():
        w = fm.Wad(pasta_do_jogo() / f'DATA/FINAL/Maps/Shipping/{m}.wad.client')
        t = [_abrir_tex(w.ler(int(h, 16)), 256)[..., :3].reshape(-1, 3) / 255 for h, n in nomes if re.fullmatch(p, n) and int(h, 16) in w.blocos]
        c = np.concatenate(t)
        c = c[c.max(1) > .03]                                  # preto puro é sobra da textura, não chão
        z = resumo(c[::max(1, len(c) // 200000)], np.ones(len(c[::max(1, len(c) // 200000)])), 'x')
        r[k] = {q[2:]: v for q, v in z.items() if q[2:] in ('L5', 'L50', 'L95', 'C50', 'C90', 'h', 'V50', 'S50', 'paleta')} | dict(texturas=len(t))
    return r


def _limpo(r):
    """Para o banco: listas viram JSON, números sem casas inúteis."""
    s = {}
    for k, v in r.items():
        if isinstance(v, (list, dict)):
            v = json.dumps(v, ensure_ascii=False, separators=(',', ':'))
        elif isinstance(v, (float, np.floating)):
            v = round(float(v), 4) if math.isfinite(v) else None
        elif isinstance(v, np.integer):
            v = int(v)
        s[k] = v
    return s


def medir_skin(f, ch, skin, chao, base=None, imagem=None, formas=True):
    """-> (linha de `cores`, [linhas de `cores_formas`]). base: efeitos da skin 0 do campeão (conjunto de hashes). imagem(forma, dict): só desenha e entrega cada desenho, sem medir."""
    F = Ficha(f, ch, skin)
    C, esc = F.grafo(), F.esconde()
    R = F.resolver()
    sis = {h for h in R.values() if h}
    prop = sis if base is None else sis - base

    G_ = F.formas(C)
    m1, s1 = F.comeco(G_)

    def um(a, mostra, some, C=C, F=F, sis=sis, prop=prop, m1=m1, s1=s1):
        # o que o jogo mostra parado: escondidas do BIN, depois os eventos do clipe parado que já valem no quadro usado
        pose = parado(f, a, C)
        ev = [e for _, e in valor(pose['clipe'], 'mEventDataMap') or [] if e.classe == H('SubmeshVisibilityEventData') and (valor(e, 'mStartFrame') or 0) <= pose['quadro'] <= (valor(e, 'mEndFrame', -1) if (valor(e, 'mEndFrame', -1) or -1) > 0 else 1e9)] if pose['clipe'] is not None and not mostra and not some else []
        m0, s0 = ({x for e in ev for x in valor(e, k) or []} for k in ('mShowSubmeshList', 'mHideSubmeshList'))
        e0 = (F.esconde() | s0 | s1) - m0 - m1
        ver = lambda h: h in mostra or (h not in some and h not in e0)
        K = Corpo(f, a, ver, pose)
        if imagem:
            x = desenhar(f, F, a, K)
            r = x['r'] | dict(pose=K.pose, falta_textura='; '.join(x['falta']) or None)
        else:
            x, r = None, medir_corpo(f, F, a, K, chao)
            medir_efeitos(f, F, sis, r, prop)
        r['visiveis'] = [s for s in K.subs if ver(H(s))]
        return r, x, K
    a0 = F.aspecto()
    r, x, K0 = um(a0, set(), set())
    if imagem:
        imagem('inicial', x | dict(r=r))
    linha = dict(ch=ch, skin=skin, **r)
    G = []
    if not formas:
        return _limpo(linha), G
    vistos = {(str(a0['skn']), tuple(r['visiveis']), str(a0['tex']))}
    area = {s: float(K0.area[K0.M == k].sum() / K0.area.sum()) for k, s in enumerate(K0.subs)}

    def junta(nome, origem, r2, x2, extra=()):
        if imagem:
            return imagem(nome, x2 | dict(r=r2))
        d = dict(ch=ch, skin=skin, forma=nome, origem=origem, **dict(extra), **r2)
        d['forma_dE'] = distancia(r['jogo_paleta'], r2['jogo_paleta'])
        for k in ('L50', 'C50', 'contraste', 'temperatura'):
            d[f'forma_d{k}'] = r2['jogo_' + k] - r['jogo_' + k]
        d['forma_dmatiz'] = float(abs((r2['jogo_h'] - r['jogo_h'] + 180) % 360 - 180))
        d['forma_igual'] = int(d['forma_dE'] < 2 and abs(d['forma_dL50']) < 1.5)
        G.append(_limpo(d))
    for nome, origem, mostra, some, m, res in G_:
        m2, s2_ = (set(), set()) if origem == 'gear' else (m1, s1)
        a = F.aspecto(m) if m is not None else a0
        try:
            subs = K0.subs if a['skn'] == a0['skn'] else [s[0] for s in fm.ler_skn(f.arq(a['skn']))['subs']]
            novo = m is not None and (valor(m, 'simpleSkin') and str(a['skn']) != str(a0['skn']))
            e0 = set() if novo else (esc | s2_) - m2
            ver = tuple(s for s in subs if H(s) in mostra or (H(s) not in some and H(s) not in e0))
            ch_ = (str(a['skn']), ver, str(a['tex']) + (str(sorted(map(str, a['ov'].items()))) if m is not None and a['ov'] != a0['ov'] else ''))
            if ch_ in vistos or not ver:
                continue
            vistos.add(ch_)
            if not novo and not set(ver) - set(r['visiveis']) and sum(area.get(s, 0) for s in set(r['visiveis']) - set(ver)) > .4:
                continue                                       # só some com o corpo: as peças que entrariam não existem nesta malha, ou o personagem fica invisível
            if a['skn'] == a0['skn'] and origem == 'clipe':    # adereço pequeno ou troca que quase não muda o corpo
                muda = set(ver) ^ set(r['visiveis'])
                d = [s for s in muda if area.get(s, 1) > .03]
                if not d:
                    continue
            s2 = {h for h in (R | (res or {})).values() if h}
            p2 = ({h for h in res.values() if h} - sis or prop) if res else prop
            r2, x2, _ = um(a, mostra | ({H(s) for s in subs} - some if novo else set()), some or {0}, sis=s2, prop=p2, m1=m2, s1=s2_)
        except (KeyError, StopIteration, ValueError, IndexError, TypeError, AttributeError) as e:
            G.append(dict(ch=ch, skin=skin, forma=nome, origem=origem, erro=f'{type(e).__name__} {str(e)[:120]}'))
            continue
        junta(nome, origem, r2, x2)
    return _limpo(linha), G


def outros_personagens(f, ch, skin, chao, linha, imagem=None):
    """Formas que são outro personagem do mesmo WAD (Gnar grande, puma da Nidalee, gêneros da DJ Sona)."""
    G = []
    r0 = linha if imagem else dict(linha, jogo_paleta=json.loads(linha['jogo_paleta']))
    for q in _transformados().get(ch, ()):
        s = skin if f.tem(f'data/characters/{q}/skins/skin{skin}.bin') else None
        if s is None or not valor(Ficha(f, q, s).m, 'simpleSkin'):                              # os gêneros da DJ Sona existem como nome vazio na skin 0
            continue
        try:
            d, _ = medir_skin(f, q, s, chao, imagem=(lambda n, x: imagem(q, x)) if imagem else None, formas=False)
        except (KeyError, StopIteration, ValueError, IndexError, TypeError, AttributeError) as e:
            G.append(dict(ch=ch, skin=skin, forma=q, origem='personagem', erro=f'{type(e).__name__} {str(e)[:120]}'))
            continue
        if imagem:
            continue
        d.update(ch=ch, skin=skin, forma=q, origem='personagem')
        d['forma_dE'] = round(distancia(r0['jogo_paleta'], json.loads(d['jogo_paleta'])), 4)
        for k in ('L50', 'C50', 'contraste', 'temperatura'):
            d[f'forma_d{k}'] = round(d['jogo_' + k] - r0['jogo_' + k], 4)
        d['forma_dmatiz'] = round(abs((d['jogo_h'] - r0['jogo_h'] + 180) % 360 - 180), 4)
        d['forma_igual'] = int(d['forma_dE'] < 2 and abs(d['forma_dL50']) < 1.5)
        G.append(d)
    return G


@lru_cache
def _transformados():
    r = collections.defaultdict(list)
    for x in banco.consultar("SELECT b.wad, b.ch FROM campeoes b WHERE b.jogavel = 0 AND b.papel = 'forma_ou_invocacao' ORDER BY b.ch"):
        if TRANSFORMA.fullmatch(x['ch']):
            r[x['wad']].append(x['ch'])
    return dict(r)


# ------------------------------------------------------------------ extração
@lru_cache
def escopo():
    """{campeão: {skin: raridade}}: a skin 0 dos campeões jogáveis e as skins de foco."""
    r = {x['ch']: {0: 'base'} for x in banco.consultar('SELECT ch FROM campeoes WHERE jogavel = 1 ORDER BY ch')}
    for x in json.loads(FOCO.read_text()):
        if x['entra']:
            r[x['ch']][x['skin']] = x['raridade']
    return r


def _campeao(ch, chao, desenhos=None):
    """Mede tudo que falta de um campeão. -> (ch, linhas, formas, falhas). Não toca no banco."""
    from ..estudo import campeoes
    os.environ.setdefault('RAYON_NUM_THREADS', '2')
    L, G, falhas = [], [], []
    f = DoJogo(campeoes()[ch])
    try:
        cat = {x['skin']: x for x in banco.consultar('SELECT skin, nome, raridade, chroma, linha, etiquetas FROM skins WHERE ch = ?', ch)}
        papel = (banco.consultar('SELECT classe, classe2 FROM campeoes WHERE ch = ?', ch) or [{}])[0]
        try:
            base = {h for h in Ficha(f, ch, 0).resolver().values() if h}
        except (ValueError, StopIteration):
            base = set()
        for s, rar in escopo()[ch].items():
            im = (lambda n, x, s=s: desenhos.append((ch, s, n, x))) if desenhos is not None else None
            try:
                l, g = medir_skin(f, ch, s, chao, base if s else None, im)
                g += outros_personagens(f, ch, s, chao, l, im)
            except Exception as e:                             # noqa: BLE001 - uma skin fora do padrão não para as outras; vai para a lista de falhas
                falhas.append((s, f'{type(e).__name__} {str(e)[:160]}'))
                continue
            c = cat.get(s, {})
            quem = dict(raridade=rar, chroma=int(c.get('chroma') or 0), nome=c.get('nome'), linha=c.get('linha') or None, etiquetas=c.get('etiquetas'), classe=papel.get('classe'), classe2=papel.get('classe2'), versao=VERSAO)
            L.append({**l, **quem, 'formas': sum('erro' not in x for x in g)})
            G += [{'erro': None, **x, 'raridade': rar, 'versao': VERSAO} for x in g]
    finally:
        f.fecha()
    return ch, L, G, falhas


class _Miniaturas(list):
    """Guarda só a miniatura e a prova de cada desenho, não o desenho inteiro."""

    def append(self, x):
        ch, s, nome, d = x
        a = Image.fromarray(np.uint8(d['im'] * 255), 'RGBA')
        a.thumbnail((LADO - 6, LADO - 18), Image.BOX)
        r = d['r']
        super().append((ch, s, nome, np.asarray(a), {k: r[k] for k in ('pose', 'px_branco', 'px_preto', 'px_borda', 'px_furos', 'px_sem_textura', 'falta_textura')}))


def _desenha_campeao(ch):
    m = _Miniaturas()
    _, _, G, falhas = _campeao(ch, None, m)
    return ch, list(m), [(g['skin'], g['forma'], g['erro']) for g in G if g.get('erro')], falhas


def folhas(alvos=(), processos=2, prova=None):
    """Desenha todo o escopo (sem medir) em base/imagens/cor_conferencia_<raridade>_<n>.png, para olhar antes de medir. prova: json com branco/preto/borda/furos/sem textura de cada desenho."""
    from concurrent.futures import ProcessPoolExecutor, as_completed
    os.environ['RAYON_NUM_THREADS'] = '2'
    D, E = [], []
    with ProcessPoolExecutor(min(processos, 2)) as ex:
        for i, r in enumerate(as_completed([ex.submit(_desenha_campeao, c) for c in (alvos or escopo())])):
            ch, m, erros, falhas = r.result()
            D += m
            E += [(ch, *e) for e in erros] + [(ch, s, 'skin', x) for s, x in falhas]
            print(i + 1, ch, len(m), erros or '', falhas or '', flush=True)
    D.sort(key=lambda x: (x[0], x[1], x[2] != 'inicial'))
    if prova:
        Path(prova).write_text(json.dumps(dict(prova=[[c, s, n, escopo()[c][s], q] for c, s, n, _, q in D], erros=E), ensure_ascii=False))
    if alvos:
        return D
    for x in (BASE / 'imagens').glob('cor_conferencia_*.png'):
        x.unlink()
    for rar in sorted({r for c in escopo().values() for r in c.values()}):
        d = [x for x in D if escopo()[x[0]][x[1]] == rar]
        for i in range(0, len(d), 63):
            _folha(d[i:i + 63]).save(BASE / 'imagens' / f'cor_conferencia_{"default" if rar == "base" else rar}_{i // 63 + 1}.png')
    return D


def _folha(d, col=9):
    from PIL import ImageDraw
    im = Image.new('RGB', (col * LADO, -(-len(d) // col) * LADO), (74, 82, 48))
    w = ImageDraw.Draw(im)
    for i, (ch, s, n, a, q) in enumerate(d):
        x, y = i % col * LADO, i // col * LADO
        a = Image.fromarray(a, 'RGBA')
        im.paste(a, (x + (LADO - a.width) // 2, y + 16), a)
        w.text((x + 2, y + 2), f'{ch} {s}{"" if n == "inicial" else " " + n}'[:27], fill='white')
    return im


def feitos():
    try:
        tem = collections.Counter(x['ch'] for x in banco.consultar('SELECT ch FROM cores WHERE versao = ? AND raridade IS NOT NULL', VERSAO))
    except sqlite3.Error:
        return set()
    return {c for c, s in escopo().items() if tem[c] >= len(s)}


def extrair(alvos=(), processos=2):
    from concurrent.futures import ProcessPoolExecutor, as_completed
    if shutil.disk_usage(BASE).free < 1e9:
        raise SystemExit('menos de 1 GB livre no disco')
    os.environ['RAYON_NUM_THREADS'] = '2'
    con = banco.abrir()
    x = con.execute("SELECT valor FROM meta WHERE chave = 'cores_chao'").fetchone()
    if x and json.loads(x[0]).get('versao') == VERSAO:
        chao = json.loads(x[0])['chao']
    else:
        chao = chao_dos_mapas()
        con.execute("INSERT OR REPLACE INTO meta VALUES('cores_chao', ?)", (json.dumps(dict(versao=VERSAO, chao=chao)),))
        con.commit()
    pula = set() if alvos else feitos()                        # campeão pedido pelo nome é medido de novo
    fila = [c for c in (alvos or escopo()) if c not in pula]
    print(f'{len(pula)} campeões prontos, {len(fila)} na fila', flush=True)
    if not fila:
        return
    with ProcessPoolExecutor(min(processos, 2)) as ex:
        for i, r in enumerate(as_completed([ex.submit(_campeao, c, chao) for c in fila])):
            ch, L, G, falhas = r.result()
            for vez in range(20):
                try:
                    con.execute('BEGIN IMMEDIATE')             # reserva a escrita antes de ler: com BEGIN comum, outro processo gravando no meio derruba na hora, sem esperar
                    break
                except sqlite3.OperationalError:
                    if vez == 19:
                        raise
                    time.sleep(5)
            banco.gravar(con, 'cores', L, ['ch', 'skin'])
            if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'cores_formas'").fetchone():
                con.execute('DELETE FROM cores_formas WHERE ch = ?', (ch,))
            banco.gravar(con, 'cores_formas', G, ['ch', 'skin', 'forma'])
            con.execute('DELETE FROM meta WHERE chave = ?', (f'cores_falhas:{ch}',))
            if falhas:
                con.execute('INSERT INTO meta VALUES(?, ?)', (f'cores_falhas:{ch}', json.dumps(falhas, ensure_ascii=False)))
            con.commit()                                       # terminou o campeão: fica gravado
            print(f'{i + 1}/{len(fila)} {ch}: {len(L)} skins, {len(G)} formas' + ''.join(f'\n  FALHA {ch}/{s}: {m}' for s, m in falhas), flush=True)
    con.close()


# ------------------------------------------------------------------ padrões e comparação
RARIDADES = ('base', 'mythic', 'legendary', 'ultimate', 'exalted', 'transcendent')
FORA_DA_REGUA = {'ch', 'skin', 'chroma', 'versao', 'px_branco', 'px_preto', 'px_borda', 'px_furos', 'px_sem_textura', 'escala'}
CIRCULAR = {'tex_h', 'jogo_h', 'vfx_h'}                        # matiz é ângulo: percentil de 0 a 360 não quer dizer nada; ficam os histogramas


def agregar():
    """base/dados/cor_padroes.json: percentis por raridade, classe e linha de skin; cada skin rara contra a base do mesmo campeão; formas; o que não foi simulado."""
    L = banco.consultar('SELECT * FROM cores WHERE raridade IS NOT NULL')
    G = banco.consultar('SELECT * FROM cores_formas')
    num = [k for k in L[0] if k not in FORA_DA_REGUA | CIRCULAR and any(isinstance(x[k], (int, float)) for x in L) and not any(isinstance(x[k], str) for x in L)]
    grupos = {'todas': L} | {f'raridade:{r}': [x for x in L if x['raridade'] == r] for r in RARIDADES}
    for x in L:
        for c in {x['classe'], x['classe2']} - {None, ''}:
            grupos.setdefault(f'classe:{c}', []).append(x)
        if x['linha']:
            grupos.setdefault(f'linha:{x["linha"]}', []).append(x)
    grupos = {k: v for k, v in grupos.items() if len(v) >= 5}
    medidas = {}
    for k in num:
        medidas[k] = {}
        for g, x in grupos.items():
            v = [y[k] for y in x if y[k] is not None]
            if len(v) >= 5:
                medidas[k][g] = _faixa(v)
                if g == 'todas' or g.startswith('raridade:'):
                    medidas[k][g]['cortes'] = [round(float(q), 4) for q in np.percentile(v, CORTES)]
    base = {x['ch']: x for x in L if x['skin'] == 0}
    raras = [x for x in L if x['skin'] and x['ch'] in base]
    pares = {}
    for r in ('todas',) + RARIDADES[1:]:
        pares[r] = {}
        for k in num:
            d = np.array([x[k] - base[x['ch']][k] for x in raras if r in ('todas', x['raridade']) and x[k] is not None and base[x['ch']][k] is not None])
            if len(d) >= 5:
                mais, menos = int((d > 0).sum()), int((d < 0).sum())
                pares[r][k] = _faixa(d) | dict(sobe_pct=round(100 * mais / max(mais + menos, 1), 1), p=round(_p_sinal(mais, menos), 5))
    conta = lambda x, k: dict(collections.Counter(str(y[k]) for y in x if y[k] is not None).most_common())
    matiz = lambda x, k: [int(v) for v in np.histogram([y[k] for y in x if y[k] is not None], np.arange(0, 361, 30))[0]]
    tipos = {g: {k: conta(x, k) for k in ('tex_molde', 'jogo_molde', 'vfx_molde', 'foco_claro_regiao', 'foco_cor_regiao')} | {f'{k}_por_30_graus': matiz(x, k) for k in sorted(CIRCULAR)} for g, x in grupos.items() if g == 'todas' or g.startswith('raridade:')}
    fo = {}
    G_ = [x for x in G if not x['erro']]
    for g in ('todas',) + RARIDADES:
        x = [y for y in G_ if g in ('todas', y['raridade'])]
        if x:
            fo[g] = dict(formas=len(x), skins=len({(y['ch'], y['skin']) for y in x}), iguais=sum(y['forma_igual'] or 0 for y in x), origem=conta(x, 'origem'),
                         **{k: _faixa([y[k] for y in x if y[k] is not None]) for k in ('forma_dE', 'forma_dL50', 'forma_dC50', 'forma_dmatiz', 'forma_dcontraste', 'forma_dtemperatura')})
    nao = {g: dict(n=len(x), **{k: sum(bool(y[k]) for y in x) for k in ('mat_fresnel', 'mat_emissivo', 'mat_rola', 'mat_matcap', 'mat_animado', 'auto_brilho', 'fresnel_no_bin', 'reflexo_no_bin', 'emissivo_no_bin', 'trocas_no_bin', 'falta_textura')}) for g, x in grupos.items() if g in tipos}
    E = escopo()
    falhas = {x['chave'][13:]: json.loads(x['valor']) for x in banco.consultar("SELECT chave, valor FROM meta WHERE chave LIKE 'cores_falhas:%'")}
    chao = json.loads(banco.consultar("SELECT valor FROM meta WHERE chave = 'cores_chao'")[0]['valor'])['chao']
    r = dict(
        unidades='L = L* CIELAB; C, h = OKLCH; dE = CIEDE2000; S, V, pct em %; cortes = percentis 0, 5 ... 100',
        versao=VERSAO,
        cobertura=dict(esperadas=sum(map(len, E.values())), medidas=len(L), por_raridade={g: [sum(x['raridade'] == g for x in L), sum(v == g for c in E.values() for v in c.values())] for g in RARIDADES},
                       falhas=falhas, formas=len(G_), formas_com_erro=[[x['ch'], x['skin'], x['forma'], x['erro']] for x in G if x['erro']]),
        nao_simulado=nao, chao=chao, medidas=medidas, pares=pares, tipos=tipos, formas=fo)
    PADROES.parent.mkdir(parents=True, exist_ok=True)
    PADROES.write_text(json.dumps(r, ensure_ascii=False, separators=(',', ':')).replace('"medidas":{"', '\n"medidas":{"').replace('},"pares"', '},\n"pares"'))
    print(f'{len(L)} skins, {len(G_)} formas, {len(medidas)} medidas, {len(grupos)} grupos -> {PADROES}')
    return r


def medir_projeto(proj):
    """A skin de um projeto nosso, com as mesmas contas. -> linha como a de `cores`, mas com valores Python."""
    ch, skin = re.search(r'characters/([^/]+)/skins/skin(\d+)\.bin', proj.modelos()['principal']['bin'].lower()).groups()
    x = banco.consultar("SELECT valor FROM meta WHERE chave = 'cores_chao'")
    f, g = DoProjeto(proj), None
    try:
        from ..estudo import campeoes
        g = DoJogo(campeoes()[proj.wad.lower()])               # a base de comparação é a da Riot: num projeto que troca a skin 0, ela seria a nossa
        base = {h for h in Ficha(g, ch, 0).resolver().values() if h}
        l, _ = medir_skin(f, ch, int(skin), json.loads(x[0]['valor'])['chao'] if x else chao_dos_mapas(), base if int(skin) else None, formas=False)
    finally:
        f.fecha()
        if g:
            g.fecha()
    return l


def _no_catalogo(proj):
    """O registro da partida e o da skin 0, a outra ponta da conta. Sem ele não há comparação: recusa com o motivo."""
    from ..catalogo_comparacao import consultar, exigir
    return exigir(consultar(proj.pasta, ids=[f'{proj.campeao}/0']))


def comparar(proj, contra='todas'):
    """proj: Projeto (ou nome). contra: 'todas' ou 'raridade:legendary' etc. -> {medida: dict(valor, percentil, faixa (p10, p90), desvio, contra_base)}; contra_base = o mesmo valor menos o da skin 0 do campeão, e o percentil disso entre as skins raras."""
    if not hasattr(proj, 'cfg'):
        from ..projeto import Projeto
        proj = Projeto(proj)
    catalogo = _no_catalogo(proj)
    Z = json.loads(PADROES.read_text())
    l = medir_projeto(proj)
    b = (banco.consultar('SELECT * FROM cores WHERE ch = ? AND skin = 0', l['ch']) or [{}])[0]
    r = {}
    for k, g in Z['medidas'].items():
        if l.get(k) is None or contra not in g:
            continue
        r[k] = _na_regua(l[k], g[contra])
        q = Z['pares']['todas'].get(k)
        if q and b.get(k) is not None:
            d = l[k] - b[k]
            r[k]['contra_base'] = dict(valor=round(d, 4), faixa=(q['p10'], q['p90']), fora=bool(d < q['p10'] or d > q['p90']))
    return r | dict(catalogo=catalogo)


def mostrar(r):
    if 'catalogo' in r:
        from ..catalogo_comparacao import resumo as registro
        print(registro(r['catalogo']))
        r = {k: x for k, x in r.items() if k != 'catalogo'}
    fora = sorted((k for k in r if r[k]['desvio']), key=lambda k: -abs(r[k]['desvio']))
    print(f'{len(r)} medidas, {len(fora)} fora da faixa p10–p90 da Riot')
    print(f'{"medida":28}{"nosso":>9}{"p10":>9}{"p90":>9}{"percentil":>11}{"desvio":>8}')
    for k in fora:
        x = r[k]
        print(f'{k:28}{x["valor"]:9.3g}{x["faixa"][0]:9.3g}{x["faixa"][1]:9.3g}{x["percentil"]:11.0f}{x["desvio"]:+8.2f}')


def comando(proj, a):
    """./f cor NOME"""
    from . import colorimetria as co
    Z = co.padroes()
    if a.contra not in Z['medidas']['jogo_L50']:
        raise SystemExit(f'grupo {a.contra!r} não existe. Há: ' + ', '.join(k for k in Z['medidas']['jogo_L50']))
    from ..catalogo_comparacao import resumo as registro
    print(registro(_no_catalogo(proj)))
    l = medir_projeto(proj)
    b = (banco.consultar('SELECT * FROM cores WHERE ch = ? AND skin = 0', l['ch']) or [{}])[0]
    print(f"{proj.nome} contra {Z['medidas']['jogo_L50'][a.contra]['n']} skins ({a.contra}) e contra a padrão do campeão")
    for k, n in (('jogo_paleta', 'na câmera do jogo'), ('vfx_paleta', 'dos efeitos')):
        print(f'paleta {n}: {co.paleta(l.get(k))}\n   padrão da Riot: {co.paleta(b.get(k))}')
    fora = co.tabela(l, Z, a.contra, ('padrão', b), so_fora=not a.tudo)
    print(f'{fora} parâmetros fora da faixa' + ('' if a.tudo else '; os de dentro: --tudo') + '. Fora da faixa é convite a olhar, não erro. A prévia não tem o shader nem a luz do jogo')
    print(f'próximo: ./f estilo {proj.nome} --pose idle1:0   (prancha ao lado dos campeões mais parecidos em cor)')


if __name__ == '__main__':
    from . import cor                                          # o mesmo módulo que os processos filhos importam
    o, *resto = sys.argv[1:] or ['']
    if o == 'extrair':
        cor.extrair(resto)
    elif o == 'folhas':
        cor.folhas(prova=resto[0] if resto else None)
    elif o == 'agregar':
        cor.agregar()
    elif o == 'comparar':
        from ..projeto import Projeto
        cor.mostrar(cor.comparar(Projeto(resto[0])))
    else:
        print(__doc__)
