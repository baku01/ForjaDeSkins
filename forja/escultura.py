"""Escultor por código: corpo novo feito de músculos (elipsoides e cones) sobre os ossos do jogo.

Fluxo: lista de `Musculo` -> campo de distância -> malha -> redução e UV no Blender -> pesos.
Esculpe só a metade esquerda (x >= 0) e espelha: simetria perfeita e o dobro de textura.
"""
from dataclasses import dataclass
import tempfile
from pathlib import Path
import numpy as np
from .esqueleto import unit


@dataclass
class Musculo:
    """Elipsoide (`b` None): centro a, raios r (3). Cone redondo: de a até b, raios r (2).

    osso: nome do osso (sem lado: 'Shoulder' vira L_/R_) ou 'tronco' = repartido pela altura.
    k: suavidade da fusão com o resto (m). eixo: inclina o elipsoide (vetor que vira o Z dele).
    """
    osso: str
    a: tuple
    r: tuple
    b: tuple = None
    k: float = .035
    eixo: tuple = None
    grupo: int = 0              # grupos diferentes não se fundem (ex.: duas coxas)


def distancia(m, p):
    a = np.array(m.a, float)
    if m.b is None:
        q = p - a
        if m.eixo is not None:
            z = unit(np.array(m.eixo, float))
            x = unit(np.cross((0, 1, 0), z))
            q = q @ np.stack([x, np.cross(z, x), z], 1)
        r = np.broadcast_to(np.array(m.r, float), 3)
        k0, k1 = np.linalg.norm(q / r, axis=-1), np.linalg.norm(q / r ** 2, axis=-1)
        return np.where(k1 > 1e-9, k0 * (k0 - 1) / np.maximum(k1, 1e-9), -r.min())
    ab = np.array(m.b, float) - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - a - t[..., None] * ab, axis=-1) - (m.r[0] + (m.r[1] - m.r[0]) * t)


def campo(musculos, p):
    """Distância ao corpo: união suave na ordem da lista."""
    d = None
    for m in musculos:
        x = distancia(m, p)
        if d is None:
            d = x
        else:
            h = np.clip(m.k - np.abs(d - x), 0, None) / m.k
            d = np.minimum(d, x) - h * h * m.k / 4
    return d


def malhar(f, lo, hi, passo):
    """Superfície f=0 por surface nets (quads regulares, sem lascas). -> p, tri (normal para fora)."""
    n = np.ceil((np.array(hi) - lo) / passo).astype(int) + 1
    eixo = [lo[k] + passo * np.arange(n[k]) for k in range(3)]
    G = np.stack(np.meshgrid(*eixo, indexing='ij'), -1)
    V = np.concatenate([f(g) for g in G[:, None]]).reshape(n)
    dentro = V < 0
    s, c = np.zeros((*(n - 1), 3)), np.zeros(n - 1)
    canto = [np.array([i & 1, i >> 1 & 1, i >> 2 & 1]) for i in range(8)]
    rec = lambda A, o: A[o[0]:n[0] - 1 + o[0], o[1]:n[1] - 1 + o[1], o[2]:n[2] - 1 + o[2]]
    for i in range(8):
        for e in range(3):
            if canto[i][e]:
                continue
            a, b = canto[i], canto[i] + np.eye(3, dtype=int)[e]
            va, vb = rec(V, a), rec(V, b)
            m = (va < 0) != (vb < 0)
            t = np.where(m, va / np.where(m, va - vb, 1), 0)
            s += m[..., None] * (a + t[..., None] * np.eye(3)[e])
            c += m
    cel = c > 0
    ident = np.full(n - 1, -1)
    ident[cel] = np.arange(cel.sum())
    p = np.argwhere(cel) * passo + lo + s[cel] / c[cel][:, None] * passo
    F = []
    for e in range(3):
        u, v = [(1, 2), (2, 0), (0, 1)][e]
        a = np.moveaxis(dentro, (e, u, v), (0, 1, 2))
        I = np.moveaxis(ident, (e, u, v), (0, 1, 2))
        x = a[:-1, 1:-1, 1:-1] != a[1:, 1:-1, 1:-1]
        ii, jj, kk = np.nonzero(x)
        q = np.stack([I[ii, jj, kk], I[ii, jj + 1, kk], I[ii, jj + 1, kk + 1], I[ii, jj, kk + 1]], 1)
        inv = ~a[:-1, 1:-1, 1:-1][ii, jj, kk]
        q[inv] = q[inv][:, ::-1]
        F.append(q)
    q = np.concatenate(F)
    q = q[(q >= 0).all(1)]
    return p, np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])


def esculpir(musculos, passo=.014, triangulos=4500, relevo=None, metade=True):
    """-> p, f, uv, ilha. `metade`: só x >= 0 com costura exata em x = 0, para `espelhar`."""
    from .imagens import rodar_blender
    c = np.array([[*m.a] for m in musculos] + [[*m.b] for m in musculos if m.b is not None])
    folga = max(max(np.ravel(m.r)) for m in musculos) + .04
    lo, hi = c.min(0) - folga, c.max(0) + folga
    if metade:
        lo[0] = -passo * 2.5
    f = lambda p: campo(musculos, p)
    p, F = malhar(f, lo, hi, passo)
    if relevo is not None:
        n = gradiente(f, p)
        p = p + n * relevo(p, n)[:, None]
    # corta em x = 0: vértices do plano ficam exatamente nele
    if metade:
        F = F[(p[F][..., 0] > -passo * .55).all(1)]
        p[:, 0] = np.where(p[:, 0] < passo * .55, 0, p[:, 0])
    a = p[F]
    F = F[np.linalg.norm(np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]), axis=1) > 1e-9]
    if metade:
        F = F[~(p[F][..., 0] == 0).all(1)]
    with tempfile.TemporaryDirectory() as t:
        np.savez(f'{t}/e.npz', p=p, f=F)
        rodar_blender('acabar.py', dict(entrada=f'{t}/e.npz', saida=f'{t}/s.npz', triangulos=triangulos), t)
        d = np.load(f'{t}/s.npz')
        p, F, uv, ilha = d['p'], d['f'], d['uv'], d['ilha']
    if metade:
        p[:, 0] = np.where(np.abs(p[:, 0]) < passo * .5, 0, p[:, 0])
    return p, F, uv, ilha


def raio(musculos, centro, d, alcance=.45, passos=26):
    """Distância de `centro` à casca do volume em cada direção `d` (de fora para dentro).

    Para cabeças: a malha continua uma grade (azimute x elevação) com linhas certas na boca e nos
    olhos, e a FORMA vem dos músculos. O volume precisa ser visível inteiro a partir do centro.
    """
    t = np.full(d.shape[:-1], float(alcance))
    for _ in range(passos):
        t = np.maximum(t - .92 * campo(musculos, centro + d * t[..., None]), .02)
    return t


def gradiente(f, p, e=.004):
    return unit(np.stack([f(p + e * d) - f(p - e * d) for d in np.eye(3)], -1))


def oclusao(f, p, n, passos=(.012, .03, .06, .11)):
    """0..1: quanto o ponto está num vão. É o sombreado que dá músculo à textura."""
    o = sum((h - np.clip(f(p + n * h), 0, h)) / h * w for h, w in zip(passos, (.4, .3, .2, .1)))
    return 1 - np.clip(o, 0, 1)


def sulcos(musculos, p, largura=.007, minimo=.05):
    """0..1 nas divisas entre músculos vizinhos: a linha que o artista pinta para definir o corpo."""
    D = np.sort(np.stack([distancia(m, p) for m in musculos if max(np.ravel(m.r)) > minimo], -1), -1)
    return np.exp(-((D[..., 1] - D[..., 0]) / largura) ** 2)


def empacotar(uv, ilha, w, h, margem=.006):
    """Arruma as ilhas em prateleiras num retângulo w x h (em UV), com a maior escala que couber."""
    k = ilha.max() + 1
    lo = np.array([uv[ilha == i].min(0) for i in range(k)])
    tam = np.array([uv[ilha == i].max(0) for i in range(k)]) - lo
    gira = tam[:, 1] > tam[:, 0]
    dim = np.where(gira[:, None], tam[:, ::-1], tam)
    ordem = np.argsort(-dim[:, 1])

    def tenta(s):
        x = y = alt = 0.
        pos = np.zeros((k, 2))
        for i in ordem:
            a, b = dim[i] * s + margem
            if a > w:
                return None
            if x + a > w:
                x, y, alt = 0., y + alt, 0.
            if y + b > h:
                return None
            pos[i], x, alt = (x, y), x + a, max(alt, b)
        return pos
    a, b = 0., 50.
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if tenta(m) is not None else (a, m)
    pos = tenta(a)
    q = uv - lo[ilha]
    q = np.where(gira[ilha][:, None], q[:, ::-1], q)
    return q * a + pos[ilha] + margem / 2


def pesos(musculos, p, E, alturas, sigma=.022, lado='L', costura=1.):
    """Pesos por proximidade a cada músculo. `alturas`: [(z, osso)] reparte o 'tronco'.

    costura: altura (m) acima da qual os lados se fundem em x=0. Abaixo dela pé e dedo perto do eixo
    NÃO podem dividir peso com o outro lado (viram uma cunha esticada entre os pés).
    """
    nomes = sorted({m.osso for m in musculos})
    D = {o: np.min([distancia(m, p) for m in musculos if m.osso == o], 0) for o in nomes}
    A = np.stack([D[o] for o in nomes], 1)
    X = np.exp(-(A - A.min(1, keepdims=True)) / sigma)
    X[X < .02] = 0
    W = np.zeros((len(p), len(E)))
    z0 = np.array([z for z, _ in alturas])
    for k, o in enumerate(nomes):
        if o == 'tronco':
            i = np.clip(np.searchsorted(z0, p[:, 2]) - 1, 0, len(z0) - 2)
            t = np.clip((p[:, 2] - z0[i]) / (z0[i + 1] - z0[i]), 0, 1)
            t = t * t * (3 - 2 * t)
            ids = np.array([E.id(n) for _, n in alturas])
            np.add.at(W, (np.arange(len(p)), ids[i]), X[:, k] * (1 - t))
            np.add.at(W, (np.arange(len(p)), ids[i + 1]), X[:, k] * t)
        else:
            nome = o if o.lower() in [n.lower() for n in E.nomes] else f'{lado}_{o}'
            W[:, E.id(nome)] += X[:, k]
    if lado == 'L':             # na costura central, os dois lados dividem igual
        meio = np.clip(1 - p[:, 0] / .05, 0, 1) * .5 * np.clip((p[:, 2] - costura) / .06, 0, 1)
        for i, n in enumerate(E.nomes):
            if n.startswith('L_') and W[:, i].any():
                j = E.id('R_' + n[2:])
                W[:, i], W[:, j] = W[:, i] * (1 - meio) + W[:, j] * meio, W[:, i] * meio + W[:, j] * (1 - meio)
    b = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, b, 1)
    return b, w / w.sum(1, keepdims=True)


def espelhar(p, f, uv, b, w, E):
    """Lado direito: x trocado, ossos L_ <-> R_, mesma UV."""
    troca = np.arange(len(E))
    for i, n in enumerate(E.nomes):
        if n[:2] in ('L_', 'R_') and ('RL'[n[0] == 'R'] + n[1:]) in E.nomes:
            troca[i] = E.nomes.index('RL'[n[0] == 'R'] + n[1:])
    return p * [-1, 1, 1], f[:, [0, 2, 1]], uv, troca[b], w


def tampar(p, f):
    """Fecha cada contorno aberto com um leque (soldando por posição). -> triângulos e centros."""
    g, prim = np.unique(np.round(p, 5), axis=0, return_index=True)
    id_ = np.unique(np.round(p, 5), axis=0, return_inverse=True)[1].ravel()
    e = np.concatenate([id_[f[:, [0, 1]]], id_[f[:, [1, 2]]], id_[f[:, [2, 0]]]])
    s = {tuple(x) for x in e.tolist()}
    prox = {a: b for a, b in s if (b, a) not in s}
    laços = []
    while prox:
        a = next(iter(prox))
        l = [a]
        while l[-1] in prox:
            l.append(prox.pop(l[-1]))
        laços.append(prim[l[:-1] if l[0] == l[-1] else l])
    return laços


def vestir(f, p, n, teto=.06, raio=.055, sobra=.0):
    """Empurra a malha EXISTENTE até o volume esculpido, sem trocar aresta, UV ou peso.

    É o jeito de mudar o corpo sem o problema de encaixar um modelo em outro. O deslocamento
    é espalhado aos vizinhos num raio: placa de armadura anda junto com a pele de baixo e não
    é atravessada por ela. -> deslocamento (N,3)
    """
    q, d = p.copy(), np.zeros_like(p)
    for _ in range(4):
        x = np.clip(-f(q) + sobra, 0, teto)
        g = unit(gradiente(f, q) + .5 * n)
        d = d + g * (x * .7)[:, None]
        L = np.linalg.norm(d, axis=1, keepdims=True)
        d = d * np.minimum(1, teto / np.maximum(L, 1e-9))
        q = p + d
    r = np.empty_like(d)
    for a in range(0, len(p), 1000):
        D = np.linalg.norm(p[a:a + 1000, None] - p[None], axis=-1)
        w = np.exp(-(D / (raio * .5)) ** 2) * (D < raio * 1.6)
        r[a:a + 1000] = w @ d / w.sum(1, keepdims=True)
    return r


def pesos_vizinhos(p, base, b, w, J, k=8):
    """Copia pesos da malha da Riot mais próxima: a peça nova mexe igual ao que está embaixo."""
    B, S = np.zeros((len(p), 4), int), np.zeros((len(p), 4))
    for i, x in enumerate(p):
        d = np.linalg.norm(base - x, axis=1)
        q = np.argpartition(d, k)[:k]
        h = 1 / np.maximum(d[q], .004) ** 2
        t = np.bincount(b[q].ravel(), (w[q] * h[:, None]).ravel(), J)
        B[i] = np.argsort(-t)[:4]
        S[i] = t[B[i]]
    return B, S / S.sum(1, keepdims=True)
