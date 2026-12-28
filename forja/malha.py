"""Construção de malha: peças novas (lâmina de tecido, tubo, casca, dente) dentro do SKN.

Tudo em coordenadas internas (metros, Z cima, frente -Y). Uma `Peca` só vira jogo em
`Malha.acrescentar`, que a põe no fim da submesh escolhida.
"""
from dataclasses import dataclass
import numpy as np
from . import formatos as fm
from .esqueleto import dir_interno, dir_jogo, para_interno, para_jogo, unit


@dataclass
class Peca:
    p: np.ndarray           # N,3
    f: np.ndarray           # T,3, anti-horário visto de fora
    uv: np.ndarray          # N,2
    ossos: np.ndarray       # N,4 índices do SKL
    pesos: np.ndarray       # N,4
    n: np.ndarray = None

    def normais(self):
        return self.n if self.n is not None else normais(self.p, self.f)


def normais(p, f, soldar=True):
    """Normal por vértice ponderada por área; `soldar` junta vértices coincidentes (costura de UV)."""
    p, f = np.asarray(p, float), np.asarray(f)
    fn = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    g = np.unique(np.round(p, 5), axis=0, return_inverse=True)[1].ravel() if soldar else np.arange(len(p))
    n = np.zeros((g.max() + 1, 3))
    for k in range(3):
        np.add.at(n, g[f[:, k]], fn)
    return unit(n[g])


def contornos(f):
    """Laços de borda de uma malha, do menor ao maior, cada um na ordem em que a superfície o percorre."""
    a = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    _, onde, n = np.unique(np.sort(a, 1), axis=0, return_inverse=True, return_counts=True)
    segue, r = dict(a[n[onde.ravel()] == 1].tolist()), []
    while segue:
        x, laco = next(iter(segue)), []
        while x in segue:
            laco.append(x)
            x = segue.pop(x)
        r.append(np.array(laco))
    return sorted(r, key=len)


def desenrolar(p, f, voltas=200):
    """UV de peça nova, sem Blender: estende a peça no plano, em metros, sem dobrar nenhum triângulo e com quase o tamanho real de cada um. -> (vértices de p que a peça usa, o lugar deles)

    A peça tem de ter uma borda só, como um disco. Tubo e bola não se estendem sem amassar: repita os vértices de um caminho de arestas (`corte`) e a peça se abre por ali."""
    u, f = np.unique(f, return_inverse=True)
    f, q = f.reshape(-1, 3), np.asarray(p, float)[u]
    fora = contornos(f)
    if len(fora) != 1:
        raise ValueError(f'a peça tem {len(fora)} bordas e só dá para estender com uma: corte-a por um caminho de arestas, repetindo os vértices dele, ou divida em mais de uma ilha')
    fora, n = fora[0], len(q)
    # partida sem dobra: borda num círculo, cada ponto de dentro no meio dos vizinhos (Tutte)
    passo = np.linalg.norm(q[fora] - np.roll(q[fora], 1, 0), axis=1)
    g = 2 * np.pi * np.cumsum(passo) / passo.sum()
    a = np.unique(np.concatenate([f[:, [i, j]] for i in range(3) for j in range(3) if i != j]), axis=0)
    viz = np.bincount(a[:, 0], minlength=n)
    L, alvo = np.diag(viz.astype(float)), np.zeros((n, 2))
    L[a[:, 0], a[:, 1]] = -1
    L[fora], alvo[fora] = 0, np.c_[np.cos(g), np.sin(g)] * passo.sum() / 2 / np.pi
    L[fora, fora] = 1
    X = np.linalg.solve(L, alvo)
    # depois cada triângulo puxa para o tamanho que tem na peça (ARAP), e quem dobraria outro espera a volta seguinte
    e1, e2 = q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]]
    x1 = np.maximum(np.linalg.norm(e1, axis=1), 1e-9)
    x2 = (e1 * e2).sum(1) / x1
    y2 = np.sqrt(np.maximum((e2 * e2).sum(1) - x2 ** 2, 1e-14))
    T = np.stack([np.zeros((len(f), 2)), np.c_[x1, 0 * x1], np.c_[x2, y2]], 1)
    lado = lambda k, j: T[:, (k + j) % 3] - T[:, k]
    cot = np.stack([(lado(k, 1) * lado(k, 2)).sum(1) / (x1 * y2) for k in range(3)], 1).clip(.05, 5)
    G = np.zeros((n, n))
    for k in range(3):
        i, j = f[:, (k + 1) % 3], f[:, (k + 2) % 3]
        for z, s in (((i, j), -1), ((j, i), -1), ((i, i), 1), ((j, j), 1)):
            np.add.at(G, z, s * cot[:, k])
    G[0], G[0, 0] = 0, 1
    G = np.linalg.inv(G)
    area = lambda X: np.linalg.det(X[f][:, 1:] - X[f][:, :1])
    vira = np.sign(area(X).sum())
    meio = lambda X: np.stack([np.bincount(a[:, 0], X[a[:, 1], c], n) for c in (0, 1)], 1) / viz[:, None]
    longe = 2.5 * np.bincount(a[:, 0], np.linalg.norm(q[a[:, 0]] - q[a[:, 1]], axis=1), n) / viz
    for volta in range(voltas):
        D = X[f] - X[f].mean(1, keepdims=True)
        U, _, V = np.linalg.svd(np.einsum('nki,nkj->nij', D, T - T.mean(1, keepdims=True)))
        U[:, :, 1] *= np.sign(np.linalg.det(U @ V))[:, None]
        R, b = U @ V, np.zeros((n, 2))
        for k in range(3):
            i, j = (k + 1) % 3, (k + 2) % 3
            d = np.einsum('nij,nj->ni', R, T[:, i] - T[:, j]) * cot[:, k, None]
            np.add.at(b, f[:, i], d)
            np.add.at(b, f[:, j], -d)
        b[0] = 0
        Y = G @ b
        Z = X + .5 * (Y - Y.mean(0) + X.mean(0) - X)
        if volta % 40 == 39:      # quem ficou preso do lado errado pula para o meio dos vizinhos
            m = meio(Z)
            k = np.linalg.norm(Z - m, axis=1) > longe
            Z[k], X[k] = m[k], m[k]
        while (k := np.unique(f[area(Z) * vira <= 0])).size and (Z[k] != X[k]).any():
            Z[k] = X[k]
        X = Z
    return u, X - X.mean(0)


def suavizar_pesos(p, f, b, w, J, voltas=4, forca=.6):
    """Espalha os pesos pelos vizinhos da malha (soldada): tira a dobra dura que estica a textura no movimento."""
    g = np.unique(np.round(p, 5), axis=0, return_inverse=True)[1].ravel()
    n = g.max() + 1
    W, c = np.zeros((n, J)), np.bincount(g, minlength=n)
    np.add.at(W, (g[:, None], b), w)
    W /= c[:, None]
    a = g[f]
    e = np.unique(np.sort(np.concatenate([a[:, [0, 1]], a[:, [1, 2]], a[:, [2, 0]]]), 1), axis=0)
    e = e[e[:, 0] != e[:, 1]]
    grau = np.bincount(e.ravel(), minlength=n)[:, None]
    for _ in range(voltas):
        S = np.zeros_like(W)
        np.add.at(S, e[:, 0], W[e[:, 1]])
        np.add.at(S, e[:, 1], W[e[:, 0]])
        W = np.where(grau > 0, W * (1 - forca) + forca * S / np.maximum(grau, 1), W)
    W = W[g]
    b = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, b, 1)
    return b, w / w.sum(1, keepdims=True)


def rigido(n, osso):
    b, w = np.zeros((n, 4), int), np.zeros((n, 4))
    b[:, 0], w[:, 0] = osso, 1
    return b, w


def pesos_cadeia(s, ossos, raiz=None):
    """Pesos suaves ao longo de uma cadeia. `s` 0..1 da raiz à ponta. O osso i cobre [i, i+1]/k.

    O peso é dividido entre dois ossos vizinhos: dobra sem degrau. `raiz` = osso do corpo
    que segura o começo, para a peça não descolar.
    """
    c = ([raiz] if raiz is not None else []) + list(ossos)
    k = len(ossos)
    x = np.clip(np.asarray(s, float) * k - .5 + (raiz is not None), 0, len(c) - 1)
    i = np.minimum(x.astype(int), len(c) - 1)
    j, t = np.minimum(i + 1, len(c) - 1), x - i
    t = t * t * (3 - 2 * t)
    b, w = np.zeros((len(x), 4), int), np.zeros((len(x), 4))
    c = np.array(c)
    b[:, 0], b[:, 1], w[:, 0], w[:, 1] = c[i], c[j], 1 - t, t
    return b, w


def grade(m, n, fecha=False):
    """Triângulos de uma grade m x n (índice = i*n + j). `fecha` liga a última coluna à primeira."""
    i, j = np.meshgrid(np.arange(m - 1), np.arange(n - (not fecha)), indexing='ij')
    a, b = i * n + j, i * n + (j + 1) % n
    c, d = a + n, b + n
    return np.concatenate([np.stack([a, b, d], -1).reshape(-1, 3), np.stack([a, d, c], -1).reshape(-1, 3)])


def reamostrar(p, n):
    """Curva com n pontos equidistantes passando pelos pontos de controle (Catmull-Rom)."""
    p = np.asarray(p, float)
    q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    t = np.linspace(0, len(p) - 1, 40 * len(p))
    i = np.minimum(t.astype(int), len(p) - 2)
    u = (t - i)[:, None]
    a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
    r = .5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u ** 2 + (3 * b - a - 3 * c + d) * u ** 3)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(r, axis=0), axis=1))]
    return np.stack([np.interp(np.linspace(0, L[-1], n), L, r[:, k]) for k in range(3)], 1)


def referencial(c, cima=(0, 0, 1)):
    """Quadros sem torção ao longo da curva: tangente, lado, normal."""
    t = unit(np.gradient(c, axis=0))
    lado = np.cross(t[0], cima)
    if np.linalg.norm(lado) < 1e-3:
        lado = np.cross(t[0], (0, 1, 0))
    L = [unit(lado)]
    for i in range(1, len(c)):
        L.append(unit(L[-1] - t[i] * (L[-1] @ t[i])))
    L = np.array(L)
    return t, L, np.cross(L, t)


def tubo(curva, raios, lados=8, achatar=1., uv=(0, 0, 1, 1), cima=(0, 0, 1)):
    """Tentáculo, língua, chifre, corda. `raios` por ponto; o último perto de 0 fecha a ponta.

    -> p, f, uv, s (0..1 no comprimento)
    """
    c = np.asarray(curva, float)
    m = len(c)
    _, L, N = referencial(c, cima)
    a = np.linspace(0, 2 * np.pi, lados + 1)      # coluna repetida: costura de UV
    r = np.broadcast_to(raios, m)[:, None, None]
    p = c[:, None] + r * (np.cos(a)[None, :, None] * L[:, None] + achatar * np.sin(a)[None, :, None] * N[:, None])
    s = np.linspace(0, 1, m)
    U = np.stack(np.broadcast_arrays(uv[0] + (uv[2] - uv[0]) * a[None] / (2 * np.pi), uv[1] + (uv[3] - uv[1]) * s[:, None]), -1)
    f = grade(m, lados + 1)
    # confere o sentido: normal para fora
    p = p.reshape(-1, 3)
    if (np.cross(p[f[0, 1]] - p[f[0, 0]], p[f[0, 2]] - p[f[0, 0]]) @ (p[f[0]].mean(0) - c[:2].mean(0))) < 0:
        f = f[:, [0, 2, 1]]
    return p, f, U.reshape(-1, 2), np.repeat(s, lados + 1)


def tentaculo(curva, raio, lados=10, passos=18, fios=2, ramos=4, semente=0, ramo=.30, gota=True, serra=0, dobras=1, espinho=1.25):
    """Tentáculo vivo: tronco nodoso, fios trançados em volta e ramos que terminam em gota.

    serra: quantos espinhos no lado de fora da curva, deitados para a ponta (perna de aranha, cauda).
    dobras: quantas vezes o comprimento percorre a faixa de textura, indo e voltando (ímpar). Peça longa com
            uma volta só estica a pintura; `passos` precisa ser dobras*k + 1 para haver anel em cada volta.
    raio: (posições 0..1, raios). -> p, f, uv (u volta, v comprimento), s (0..1 na cadeia, para `pesos_cadeia`)
    """
    g = np.random.default_rng(semente)
    c = reamostrar(curva, passos)
    s = np.linspace(0, 1, passos)
    r = np.interp(s, *raio)
    nos = 1 + .16 * np.sin(s * 23 + g.uniform(0, 6)) * np.sin(s * 9.7 + g.uniform(0, 6))
    p, f, uv, v = tubo(c, r * nos, lados)
    cc = np.repeat(c, lados + 1, 0)                     # músculo torcido: sulcos em espiral no tronco
    p = cc + (p - cc) * (1 + .13 * np.cos(2 * np.pi * (3 * uv[:, :1] + 1.6 * v[:, None])))
    L_ = np.linalg.norm(np.diff(c, axis=0), axis=1).sum()
    assert (passos - 1) % dobras == 0, 'passos deve ser dobras*k + 1'
    if dobras > 1:
        d = np.arange(dobras + 1)
        uv[:, 1] = np.interp(v, d / dobras, np.where(d == dobras, 1., np.where(d % 2, .86, .06)))
    partes = [(p, f, uv, v)]
    _, X, Y = referencial(c)
    T = unit(np.gradient(c, axis=0))
    for i in range(serra):
        s0 = .13 + .74 * (i + g.uniform(.25, .75)) / serra
        em = lambda A: np.array([np.interp(s0, s, A[:, k]) for k in range(3)])
        o, t, r0 = em(c), unit(em(T)), np.interp(s0, s, r)
        fora = o - c.mean(0)
        fora = unit(fora - t * (fora @ t))
        a = (1 if i % 2 else -1) * g.uniform(.05, .55)
        fora = fora * np.cos(a) + np.cross(t, fora) * np.sin(a)
        H = r0 * espinho * g.uniform(.65, 1.15)
        q = o + np.array([.55 * r0 * fora, (.9 * r0 + .25 * H) * fora + .15 * H * t, (.9 * r0 + .70 * H) * fora + .60 * H * t, (.9 * r0 + H) * fora + 1.25 * H * t])
        q_, f_, uv_, _v = tubo(q, r0 * np.array([.62, .46, .22, .004]), 4)
        partes.append((q_, f_, uv_ * [.35, .22] + [g.uniform(0, .6), .72], np.full(len(q_), s0)))
    for i in range(fios):
        m = (passos + 4) * 4 // 7          # costura e pontas não simplificam depois: tendão fino já nasce leve
        t = np.linspace(.0, g.uniform(.72, .92), m)
        a = 2 * np.pi * (i / max(1, fios) + g.uniform(1.1, 1.9) * t) + g.uniform(0, 1)
        em = lambda A: np.stack([np.interp(t, s, A[:, k]) for k in range(3)], 1)
        rr = np.interp(t, s, r)
        q = em(c) + (em(X) * np.cos(a)[:, None] + em(Y) * np.sin(a)[:, None]) * (rr * 1.04)[:, None]
        q_, f_, uv_, v_ = tubo(q, np.maximum(rr * .30 * np.interp(t / t[-1], [0, .1, .85, 1], [1, 1, .7, .02]), .0004), 4)
        partes.append((q_, f_, uv_ * [.30, t[-1]] + [i * .33, 0] if dobras == 1 else np.c_[uv_[:, 0] * .3 + i * .33, .06 + .8 * np.abs((v_ * t[-1] * dobras + 1) % 2 - 1)], v_ * t[-1]))      # u proporcional à volta: textura não estica
    for i in range(ramos):
        s0 = .28 + .58 * (i + g.uniform(.1, .9)) / ramos
        j = int(round(s0 * (passos - 1)))
        a = g.uniform(0, 2 * np.pi)
        lado = X[j] * np.cos(a) + Y[j] * np.sin(a)
        t = unit(np.gradient(c, axis=0))[j]
        giro = np.cross(t, lado)
        C = L_ * ramo * g.uniform(.55, 1.) * (1.15 - .5 * s0)
        q = c[j] + C * np.array([0 * t, .28 * t + .30 * lado, .42 * t + .66 * lado + .16 * giro, .70 * t + .74 * lado + .34 * giro, .82 * t + .98 * lado + .26 * giro])
        r0 = r[j] * .62
        k = 9 if gota else 7
        rr = r0 * (np.array([1.5, .95, .70, .55, .42, .34, .50, .60, .02]) if gota else np.array([1.4, .95, .75, .58, .42, .24, .02]))
        q_, f_, uv_, v_ = tubo(reamostrar(q, k), rr, 6)
        partes.append((q_, f_, uv_ * [.45, C / L_ * 1.1] + [g.uniform(0, .5), .87 - C / L_ * 1.1], np.clip(s0 + .12 * v_, 0, 1)))
    return juntar(*partes)


def derreter(p, f, b, w, J, lados=12, passos=15, grossura=1.3, largura=.92, espinhos=3, semente=0, fios=0):
    """Troca uma peça rígida (lâmina, ombreira, shuriken) por uma garra orgânica de mesma silhueta.

    Mede centro, largura e espessura em fatias ao longo do eixo maior e refaz ali um tendão torcido,
    com espinhos curvos. Pesos vêm dos vértices originais: golpe, eventos e escala da Riot continuam valendo.
    -> p, f, uv, b, w. Peça que pertence a dois ossos rígidos deve ser separada antes: aqui os pesos se misturam e ela esticaria.
    """
    g = np.random.default_rng(semente)
    u = np.unique(f)
    k = g.dirichlet((1, 1, 1), (len(f), 24))
    a = np.concatenate([p[u], np.einsum('tsk,tkd->tsd', k, p[f]).reshape(-1, 3)])
    o = a.mean(0)
    V = np.linalg.svd(a - o, full_matrices=False)[2]
    if V[0] @ (0, 0, -1.) < 0:                         # raiz em cima, ponta embaixo
        V[0] *= -1
    V[2] = np.cross(V[0], V[1])
    x = (a - o) @ V.T
    e = np.linspace(x[:, 0].min(), x[:, 0].max(), passos)
    h = (e[1] - e[0]) * .75
    lo, hi = np.array([[x[np.abs(x[:, 0] - z) <= h][:, 1:].min(0) if (np.abs(x[:, 0] - z) <= h).any() else [np.nan] * 2 for z in e],
                       [x[np.abs(x[:, 0] - z) <= h][:, 1:].max(0) if (np.abs(x[:, 0] - z) <= h).any() else [np.nan] * 2 for z in e]])
    for A in (lo, hi):
        for q in range(2):
            m = np.isnan(A[:, q])
            A[m, q] = np.interp(e[m], e[~m], A[~m, q])
            A[:, q] = np.convolve(np.pad(A[:, q], 1, 'edge'), [.25, .5, .25], 'valid')
    c, r = (lo + hi) / 2, (hi - lo) / 2
    s = np.linspace(0, 1, passos)
    fim = np.interp(s, [0, .06, .14, .80, .93, 1], [.05, .75, 1, 1, .62, .01])
    t = 2 * np.pi * np.linspace(0, 1, lados + 1)
    fibra = 1 + .11 * np.cos(4 * t[None] + 9 * s[:, None]) + .07 * np.cos(2 * t[None] - 17 * s[:, None] + 1)
    A = np.cos(t)[None] * (r[:, :1] * largura * fim[:, None]) * fibra
    B = np.sin(t)[None] * np.abs(np.sin(t))[None] ** .35 * (np.maximum(r[:, 1:], r[:, :1] * .16) * grossura * fim[:, None]) * fibra
    P = np.stack([np.broadcast_to(e[:, None], A.shape), c[:, :1] + A, c[:, 1:] + B], -1).reshape(-1, 3)
    F = grade(passos, lados + 1)
    if (np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]) * (P[F].mean(1) - np.repeat(np.c_[e, c], lados + 1, 0)[F[:, 0]])).sum() < 0:
        F = F[:, [0, 2, 1]]
    uv = np.stack(np.broadcast_arrays(t[None] / (2 * np.pi), s[:, None]), -1).reshape(-1, 2)
    partes = [(P, F, uv)]
    C = e[-1] - e[0]
    for i in range(fios):                               # tendões finos enrolados na lâmina, soltando na ponta
        z = np.linspace(.03, g.uniform(.62, .9), 9)
        q = 2 * np.pi * (i / fios + g.uniform(.7, 1.2) * z)
        em = lambda v: np.interp(z, s, v)
        k = np.stack([em(e), em(c[:, 0]) + np.cos(q) * em(r[:, 0]) * largura * 1.06, em(c[:, 1]) + np.sin(q) * em(np.maximum(r[:, 1], r[:, 0] * .16)) * grossura * 1.10], -1)
        t_ = tubo(k, np.maximum(np.interp(z, [0, .1, .6, 1], [.016, .015, .009, .001]) * min(1.3, C / .8), .0006), 4)
        partes.append((t_[0], t_[1], t_[2] * [.22, z[-1]] + [.3 * i + .1, 0]))
    for i in range(espinhos):
        j = int(np.clip(round((.18 + .60 * (i + g.uniform(.2, .8)) / espinhos) * (passos - 1)), 1, passos - 2))
        q = 1 if (i + semente) % 2 else -1
        R = r[j, 0] * largura
        d = min(C * .20, .16) * g.uniform(.7, 1.15)
        z0 = np.array([e[j], c[j, 0] + q * R * .72, c[j, 1]])
        k = z0 + np.array([[0, 0, 0], [d * .45, q * d * .34, g.uniform(-.1, .1) * d], [d * 1.05, q * d * .40, g.uniform(-.2, .2) * d], [d * 1.6, q * d * .16, 0]])
        z = tubo(reamostrar(k, 5), np.array([1., .74, .46, .22, .01]) * max(.010, min(R * .42, d * .22)), 5)
        partes.append((z[0], z[1], z[2] * [.35, d * 1.6 / C] + [.3, 1 - d * 1.6 / C]))
    P, F, uv = juntar(*partes)
    P = P @ V + o
    return P, F, uv, *pesos_vizinhos(P, p[u], b[u], w[u], J, min(6, len(u) - 1))


def lamina(p, uv, espessura=.004):
    """Tecido, asa ou capa: grade (m, n, 3) -> frente e verso com espessura e borda.

    O jogo não desenha o verso de um triângulo; tecido de uma face some por trás.
    """
    p, uv = np.asarray(p, float), np.asarray(uv, float)
    m, n = p.shape[:2]
    f, P = grade(m, n), p.reshape(-1, 3)
    N = normais(P, f, False)
    A, B = P + N * espessura / 2, P - N * espessura / 2
    borda = np.r_[np.arange(n), np.arange(2, m) * n - 1, np.arange(m * n - 1, (m - 1) * n - 1, -1), np.arange(m - 2, 0, -1) * n]
    prox, k = np.roll(borda, -1), m * n
    fb = np.concatenate([np.c_[borda, borda + k, prox], np.c_[prox, borda + k, prox + k]])
    return np.concatenate([A, B]), np.concatenate([f, f[:, [0, 2, 1]] + k, fb]), np.tile(uv.reshape(-1, 2), (2, 1))


def espelhar(p, f, uv):
    return p * [-1, 1, 1], f[:, [0, 2, 1]], uv


def juntar(*q):
    """Une (p, f, uv[, ...]) com os mesmos campos extras por vértice."""
    o, F = 0, []
    for x in q:
        F.append(x[1] + o)
        o += len(x[0])
    return tuple(np.concatenate([x[k] for x in q]) if k != 1 else np.concatenate(F) for k in range(len(q[0])))


def componentes(p, f):
    """Peças soltas (soldando por posição). -> rótulo por vértice."""
    f = np.asarray(f, int)
    g = np.unique(np.round(p, 4), axis=0, return_inverse=True)[1].ravel()
    par = np.arange(g.max() + 1)

    def r(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for a, b, c in g[f].tolist():
        par[r(a)] = r(b)
        par[r(b)] = r(c)
    return np.array([r(i) for i in range(len(par))])[g]


class Malha:
    """SKN aberto para edição, submesh por submesh."""

    def __init__(self, caminho, E):
        self.d, self.E = fm.ler_skn(caminho), E
        v = self.d['v']
        self.p, self.n, self.uv = para_interno(v['p']), dir_interno(v['n']), v['uv'].astype(float)
        self.b, self.w = E.infl[v['b']], v['w'].astype(float)
        self.b = np.where(self.w > 0, self.b, 0)
        self.resto = v
        self.nomes = [s[0] for s in self.d['subs']]
        self.F = [self.d['idx'][i0:i0 + ni].reshape(-1, 3)[:, [0, 2, 1]].astype(int) for _, _, _, i0, ni in self.d['subs']]
        self.sub = np.zeros(len(v), int)
        for k, (_, v0, nv, _, _) in enumerate(self.d['subs']):
            self.sub[v0:v0 + nv] = k

    def dominante(self):
        return self.b[np.arange(len(self.b)), self.w.argmax(1)]

    def remover(self, nome, vertices):
        """Tira os triângulos da submesh cujos 3 vértices estão na máscara."""
        k = self.nomes.index(nome)
        self.F[k] = self.F[k][~vertices[self.F[k]].all(1)]

    def acrescentar(self, nome, q: Peca):
        k, o = self.nomes.index(nome), len(self.p)
        self.F[k] = np.concatenate([self.F[k], q.f + o])
        for a, x in (('p', q.p), ('n', q.normais()), ('uv', q.uv), ('b', q.ossos), ('w', q.pesos)):
            setattr(self, a, np.concatenate([getattr(self, a), x]))
        self.sub = np.r_[self.sub, np.full(len(q.p), k)]
        novo = np.zeros(len(q.p), self.resto.dtype)
        if 'cor' in novo.dtype.names:
            novo['cor'] = 255
        self.resto = np.concatenate([self.resto, novo])
        return o + np.arange(len(q.p))

    def simplificar(self, nome, erro=.002, fracao=0., peso=.03, uv=.012):
        """Tira os vértices que não fazem falta numa submesh. -> (triângulos antes, depois)

        erro: metros que a superfície pode mudar. fracao: não passa de tirar até sobrar isto do total. `peso` e `uv` dizem quanto uma
        mudança de osso ou de textura custa em metros: juntas dobráveis guardam os anéis. Borda e costura nunca se mexem.
        """
        k = self.nomes.index(nome)
        u, f = np.unique(self.F[k], return_inverse=True)
        f = f.reshape(-1, 3)
        a = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1)
        a, n = np.unique(a, axis=0, return_counts=True)
        trava = np.zeros(len(u), 'u1')
        trava[np.unique(a[n != 2])] = 1
        no = np.einsum('nk,nkd->nd', self.w[u], self.E.bind[self.b[u]][..., :3, 3])
        at = np.c_[no * peso, self.uv[u] * uv]
        g = lambda x, t='<f4': np.ascontiguousarray(x, t).tobytes()
        r = fm.nu.simplificar(g(self.p[u]), g(f, '<i4'), g(at), at.shape[1], trava.tobytes(), int(len(f) * fracao), erro)
        antes, self.F[k] = len(f), u[np.frombuffer(r, '<i4').reshape(-1, 3)]
        return antes, len(self.F[k])

    def gravar(self, caminho, E=None):
        """Renumera, descarta vértice sem uso e grava. `E` = esqueleto novo, se ganhou ossos."""
        E = E or self.E
        inv = np.full(len(E), -1)
        inv[E.infl[::-1]] = np.arange(len(E.infl))[::-1]
        ordem, F, subs, i0 = [], [], [], 0
        mapa, base = np.full(len(self.p), -1), 0
        for k, nome in enumerate(self.nomes):
            u = np.unique(self.F[k])
            assert (self.sub[u] == k).all(), f'{nome}: triângulo usa vértice de outra submesh'
            mapa[u] = base + np.arange(len(u))
            F.append(mapa[self.F[k]][:, [0, 2, 1]])
            subs.append((nome, base, len(u), i0, F[-1].size))
            ordem.append(u)
            base, i0 = base + len(u), i0 + F[-1].size
        u = np.concatenate(ordem)
        v = self.resto[u].copy()
        w = self.w[u] / self.w[u].sum(1, keepdims=True)
        b = inv[self.b[u]]
        assert (b[w > 0] >= 0).all(), 'osso usado não está na lista de influências do SKL'
        v['p'], v['n'], v['uv'] = para_jogo(self.p[u]), dir_jogo(unit(self.n[u])), self.uv[u]
        v['b'], v['w'] = np.where(w > 0, b, 0), w
        fm.gravar_skn(caminho, subs, np.concatenate(F).ravel(), v, self.d['flags'], self.d['tipo'], self.d['cauda'])
        return len(v)


# ---------------------------------------------------------------- casca que se abre e mostra o que há por baixo

def casca(peca, E, petalas, regiao, uv_dentro, folga=.012, forro=True):
    """Prepara uma peça para se ABRIR (máscara, armadura, casca): pesos nas pétalas e face de dentro.

    peca: (p, f, uv, b, w[, n]). petalas: ids dos ossos novos. regiao(p) -> (quanto abre 0..1, pesos (n, len(petalas)) somando 1).
    Fechada (ossos no repouso) ela é igual à peça de origem. O corte existe onde a peça já é feita de metades separadas.
    uv_dentro(p) -> uv da face interna, que o jogo só mostra se existir (ele não desenha o verso). -> peça (6 campos)
    """
    p, f, uv, b, w = peca[:5]
    n = peca[5] if len(peca) > 5 else normais(p, f)
    ab, wp = regiao(p)
    J = max(len(E), max(petalas) + 1)
    W = np.zeros((len(p), J))
    np.add.at(W, (np.arange(len(p))[:, None], b), w)
    W *= (1 - ab)[:, None]
    W[:, petalas] += ab[:, None] * wp
    b = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, b, 1)
    w /= w.sum(1, keepdims=True)
    fora = (p, f, uv, b, w, n)
    if not forro:                                       # peça já fechada (dente, botão): só ganha os pesos
        return fora
    fd = f[(ab[f] > .02).any(1)]
    u, inv = np.unique(fd, return_inverse=True)
    dentro = (p[u] - n[u] * folga, inv.reshape(-1, 3)[:, [0, 2, 1]], uv_dentro(p[u]), b[u], w[u], -n[u])
    return juntar(fora, dentro)


def farpas(raizes, pontas, raio, regiao, petalas, uv, sulco=.35, aneis=6, lados=4):
    """Borda rasgada de uma casca: línguas de gosma que, fechada, dormem sob a outra metade e, aberta, ficam penduradas na beira.

    raizes, pontas (n,3): cada farpa vai da raiz (na borda) à ponta (além da linha do corte). raio (n,) na raiz.
    regiao, petalas: as mesmas de `casca`; a farpa toda segue a raiz, então não estica. -> peça (6 campos)
    """
    r = []
    for a, z, k in zip(np.asarray(raizes, float), np.asarray(pontas, float), np.broadcast_to(raio, len(raizes))):
        s = np.linspace(0, 1, aneis)
        q = tubo(a + (z - a) * s[:, None], k * np.array([1.25, .62, .40, .34, .46, .02]) if aneis == 6 else k * (1 - s) ** .7, lados, sulco)
        _, wp = regiao(np.broadcast_to(a, (1, 3)))
        o = np.argsort(-wp[0])[:4]
        b, w = np.tile(np.asarray(petalas)[o], (len(q[0]), 1)), np.tile(wp[0][o] / wp[0][o].sum(), (len(q[0]), 1))
        t = np.stack([uv[0] + (uv[2] - uv[0]) * q[2][:, 0], uv[1] + (uv[3] - uv[1]) * q[2][:, 1]], -1)
        r.append((q[0], q[1], t, b, w, normais(q[0], q[1])))
    return juntar(*r)


def fios(pares, uv, raio=.0045, aneis=6, lados=3, meia=False):
    """Fios de gosma entre dois pontos presos a ossos diferentes: esticam quando eles se afastam.

    pares: [(ponto a, osso a, ponto b, osso b)]. Finos no meio. uv: caixa (x0, y0, x1, y1). -> peça (6 campos)
    meia: o fio é só metade de uma teia; engrossa em `a` e afina até `b`, onde encontra a outra metade (e onde arrebenta).
    """
    r = []
    for (a, oa, b_, ob), raio in zip(pares, np.broadcast_to(raio, len(pares))):
        a, b_ = np.asarray(a, float), np.asarray(b_, float)
        s = np.linspace(0, 1, aneis)
        c = a + (b_ - a) * s[:, None]
        q = tubo(c, raio * (.24 + .76 * (1 - s) ** 2.2 if meia else .30 + .70 * np.abs(2 * s - 1) ** 1.6), lados)
        sv = np.clip(((q[0] - a) @ (b_ - a)) / max(1e-9, (b_ - a) @ (b_ - a)), 0, 1)
        b, w = np.zeros((len(q[0]), 4), int), np.zeros((len(q[0]), 4))
        b[:, 0], b[:, 1], w[:, 0], w[:, 1] = oa, ob, 1 - sv, sv
        t = np.stack([uv[0] + (uv[2] - uv[0]) * q[2][:, 0], uv[1] + (uv[3] - uv[1]) * q[2][:, 1]], -1)
        r.append((q[0], q[1], t, b, w, normais(q[0], q[1])))
    return juntar(*r)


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


# ------------------------------------------------------------------ camadas: a pele de dentro e a que a cobre
def _face(T):
    """Normal unitária e área de cada triângulo de T (n,3,3)."""
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-20)[:, None], a / 2


def espalhar(T, cada, teto=40000):
    """Pontos espalhados por igual na área dos triângulos T, sempre os mesmos: um a cada `cada` de área, no máximo `teto`. -> (ponto, triângulo)"""
    soma = np.cumsum(_face(T)[1])
    cada = max(cada, soma[-1] / teto)
    k = np.minimum(np.searchsorted(soma, np.arange(cada / 2, soma[-1], cada)), len(T) - 1)
    i = np.arange(len(k))
    a, b = np.sqrt((i * .7548776662 + .5) % 1), (i * .5698402910 + .5) % 1
    return (T[k] * np.c_[1 - a, a * (1 - b), a * b][..., None]).sum(1), k


def cruzar(p, d, T, perto):
    """Os triângulos de T que a reta de cada ponto p, na direção unitária d, atravessa a menos de `perto`. -> (ponto, triângulo, altura: positiva à frente de d)"""
    p, d, T = (np.asarray(x, 'f4') for x in (p, d, T))
    c, L = T.mean(1), []
    raio, c2 = (np.linalg.norm(T - c[:, None], axis=2).max(1) + perto) ** 2, (c ** 2).sum(1)
    for i in range(0, len(p), 256):
        q = p[i:i + 256]
        v, f = np.nonzero((q ** 2).sum(1)[:, None] + c2 - 2 * (q @ c.T) < raio)
        v += i
        a, b, z = T[f, 1] - T[f, 0], T[f, 2] - T[f, 0], p[v] - T[f, 0]
        h, g = np.cross(d[v], b), np.cross(z, a)
        det = (a * h).sum(1)
        inv = 1 / np.where(np.abs(det) > 1e-12, det, np.inf)
        x, y, t = inv * (z * h).sum(1), inv * (d[v] * g).sum(1), inv * (b * g).sum(1)
        k = (inv != 0) & (x >= 0) & (y >= 0) & (x + y <= 1) & (np.abs(t) < perto)
        L.append((v[k], f[k], t[k]))
    return tuple(np.concatenate(x) for x in zip(*L))


def recolher(p, dentro, fora, folga=.05, alcance=.05, move=None):
    """Põe a pele de `dentro` pelo menos `folga` metros abaixo da que a cobre (`fora`; as duas são listas de triângulos de p). Mede em repouso: a folga é a margem do movimento.

    Por área, e não por vértice: triângulo grande tem as três pontas por baixo e ainda corta por cima do sulco. Cada ponto que se vê de `fora` pede ao triângulo de dentro que passa por ali, as pontas
    dele entram contra a normal de fora, e a vizinhança acompanha. `alcance`: quanto a pele pode estar por cima e ainda ser furo. `move`: máscara dos vértices que podem andar. -> posições novas"""
    g = np.unique(np.round(p, 5), axis=0, return_inverse=True)[1].ravel()
    n, D, usa = g.max() + 1, g[dentro], np.unique(dentro)
    q, k = espalhar(p[fora], 1e-4)
    d = _face(p[fora])[0][k]
    v, _, t = cruzar(q, d, p[fora], .15)
    vista = np.setdiff1d(np.arange(len(q)), v[t > 5e-4])                  # o que `fora` tem por dentro não cobre ninguém
    q, d = q[vista], d[vista]
    v, f, t = cruzar(q, d, p[dentro], max(folga, alcance))
    k = ((d[v] * _face(p[dentro])[0][f]).sum(1) > .5) & (t > -folga) & (t < alcance)
    pontas, d, falta = D[f[k]].ravel(), np.repeat(d[v[k]], 3, axis=0), np.repeat(folga + t[k], 3)
    rumo, quanto, livre = np.zeros((n, 3)), np.zeros(n), np.ones(n)
    np.add.at(rumo, pontas, d)
    rumo = unit(rumo)
    np.maximum.at(quanto, pontas, falta / np.maximum((rumo[pontas] * d).sum(1), .5))
    if move is not None:
        livre[g[usa[~move[usa]]]] = 0
    anda = -rumo * (quanto * livre)[:, None]
    a, b = np.concatenate([D[:, x] for x in ([0, 1], [1, 2], [2, 0], [1, 0], [2, 1], [0, 2])]).T
    grau = np.maximum(np.bincount(a, minlength=n), 1)
    for _ in range(6):
        m = np.stack([np.bincount(a, anda[b, x], n) for x in range(3)], 1) * (.75 * livre / grau)[:, None]
        k = np.linalg.norm(m, axis=1) > np.linalg.norm(anda, axis=1)
        anda[k] = m[k]
    novo = np.array(p, float)
    novo[usa] += anda[g[usa]]
    return novo
