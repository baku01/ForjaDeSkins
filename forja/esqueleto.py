"""Matemática de pose. Referencial interno: metros, Z para cima, frente em -Y, esquerda em +X.

Todas as funções são vetorizadas: (n quadros, ossos, 4, 4).
"""
import numpy as np
from . import formatos as fm

# jogo (x, y para cima, z) -> interno (-x, -z, y)/100
_A = np.array([[-1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)


def para_interno(p):
    return np.asarray(p, float)[..., [0, 2, 1]] * [-1, -1, 1] / 100


def dir_interno(n):
    return np.asarray(n, float)[..., [0, 2, 1]] * [-1, -1, 1]


def para_jogo(p):
    return np.asarray(p, float)[..., [0, 2, 1]] * [-1, 1, -1] * 100


def dir_jogo(n):
    return np.asarray(n, float)[..., [0, 2, 1]] * [-1, 1, -1]


def base_interna(M):
    r = _A @ M @ _A.T
    r[..., :3, 3] *= .01
    return r


def base_jogo(M):
    M = np.array(M, float)
    M[..., :3, 3] *= 100
    return _A.T @ M @ _A


def unit(a):
    return a / np.maximum(1e-9, np.linalg.norm(a, axis=-1, keepdims=True))


def trs(t, q, s):
    q = np.asarray(q, float)
    x, y, z, w = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    m = np.zeros((*q.shape[:-1], 4, 4))
    m[..., 0, 0], m[..., 0, 1], m[..., 0, 2] = 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)
    m[..., 1, 0], m[..., 1, 1], m[..., 1, 2] = 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)
    m[..., 2, 0], m[..., 2, 1], m[..., 2, 2] = 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)
    m[..., :3, :3] *= np.asarray(s)[..., None, :]
    m[..., :3, 3] = t
    m[..., 3, 3] = 1
    return m


def quat(m):
    """Rotação 3x3 -> quaternion xyzw, estável em qualquer ângulo."""
    m = np.asarray(m, float)
    a, b, c = m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]
    t = np.stack([a - b - c, b - a - c, c - a - b, a + b + c], -1)
    s = [m[..., 0, 1] + m[..., 1, 0], m[..., 0, 2] + m[..., 2, 0], m[..., 1, 2] + m[..., 2, 1]]
    d = [m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]]
    K = np.stack([np.stack([1 + t[..., 0], s[0], s[1], d[0]], -1), np.stack([s[0], 1 + t[..., 1], s[2], d[1]], -1),
                  np.stack([s[1], s[2], 1 + t[..., 2], d[2]], -1), np.stack([d[0], d[1], d[2], 1 + t[..., 3]], -1)], -2)
    q = np.take_along_axis(K, t.argmax(-1)[..., None, None], -2)[..., 0, :]
    return unit(q)


def orto(m):
    """Remove escala/cisalhamento: rotação mais próxima. Iteração polar de Newton; quem é espelhado, achatado ou não converge vai pelo SVD (mesmo resultado, 10x mais lento)."""
    m = np.asarray(m, float)[..., :3, :3]
    if m.size < 9 * 16:
        return _orto_svd(m)
    M = m.reshape(-1, 3, 3)
    cof = lambda A: np.stack([np.cross(A[:, 1], A[:, 2]), np.cross(A[:, 2], A[:, 0]), np.cross(A[:, 0], A[:, 1])], 1)      # det * inversa transposta
    det = lambda A, c: (A[:, 0] * c[:, 0]).sum(-1)
    d = det(M, cof(M))
    bom = d > 1e-3 * np.maximum(np.linalg.norm(M, axis=(1, 2)), 1e-9) ** 3
    X = M[bom] / np.cbrt(d[bom])[:, None, None]
    for _ in range(12):
        c = cof(X)
        N = .5 * (X + c / det(X, c)[:, None, None])
        fim = np.abs(N - X).max() < 1e-12 if len(X) else True
        X = N
        if fim:
            break
    R = np.empty_like(M)
    R[bom] = X
    ruim = ~bom
    ruim[bom] = np.abs(np.einsum('nij,nkj->nik', X, X) - np.eye(3)).max((1, 2)) > 1e-9
    if ruim.any():
        R[ruim] = _orto_svd(M[ruim])
    return R.reshape(m.shape)


def _orto_svd(m):
    u, _, v = np.linalg.svd(m)
    u = u.copy()
    u[..., :, 2] *= np.sign(np.linalg.det(u @ v))[..., None]
    return u @ v


def rot(eixo, graus):
    """Rotação por eixo e ângulo. `graus` pode ser (n,)."""
    ang = np.radians(graus)
    ax = np.broadcast_to(unit(np.asarray(eixo, float)), (*np.shape(ang), 3))
    x, y, z = np.moveaxis(ax, -1, 0)
    c, s = np.cos(ang), np.sin(ang)
    C = 1 - c
    return np.stack([np.stack([c + x * x * C, x * y * C - z * s, x * z * C + y * s], -1),
                     np.stack([y * x * C + z * s, c + y * y * C, y * z * C - x * s], -1),
                     np.stack([z * x * C - y * s, z * y * C + x * s, c + z * z * C], -1)], -2)


def giro_entre(a, b):
    """Menor rotação que leva a direção `a` em `b`."""
    a, b = np.broadcast_arrays(unit(np.asarray(a, float)), unit(np.asarray(b, float)))
    ax = np.cross(a, b)
    s, c = np.linalg.norm(ax, axis=-1), (a * b).sum(-1)
    ax = np.where(s[..., None] < 1e-6, np.array([0, 0, 1.]), ax)
    return rot_livre(ax, np.arctan2(s, c))


def misturar(A, B, u):
    """Vai de A (n,4,4) para B por `u` (n,) sem achatar: soma direta de matrizes passa por escala zero e os filhos herdam o defeito."""
    a, b = quat(orto(A)), quat(orto(B))
    c = (a * b).sum(-1)
    b, w = b * np.where(c < 0, -1, 1)[:, None], np.arccos(np.clip(np.abs(c), 0, 1))
    u, sn = np.asarray(u, float)[:, None], np.maximum(np.sin(w), 1e-6)[:, None]
    perto = w[:, None] < 1e-3
    q = np.where(perto, a + (b - a) * u, (np.sin((1 - u) * w[:, None]) * a + np.sin(u * w[:, None]) * b) / sn)
    e = lambda M: np.linalg.norm(M[:, :3, :3], axis=1)
    return trs(A[:, :3, 3] * (1 - u) + B[:, :3, 3] * u, q, e(A) * (1 - u) + e(B) * u)


def rot_livre(ax, rad):
    return rot(np.broadcast_to(ax, (*np.shape(rad), 3)), np.degrees(rad))


def em_torno(R, p):
    """4x4 que gira por R em torno do ponto p."""
    R = np.asarray(R, float)
    p = np.broadcast_to(p, (*R.shape[:-2], 3))
    M = np.zeros((*R.shape[:-2], 4, 4))
    M[..., :3, :3] = R
    M[..., :3, 3] = p - np.einsum('...ij,...j->...i', R, p)
    M[..., 3, 3] = 1
    return M


def mover(v):
    v = np.asarray(v, float)
    M = np.zeros((*v.shape[:-1], 4, 4))
    M[..., [0, 1, 2, 3], [0, 1, 2, 3]] = 1
    M[..., :3, 3] = v
    return M


def suavizar(a, sigma, ciclo=False):
    """Gaussiana no tempo. Em ciclo o último quadro repete o primeiro."""
    if sigma <= 0 or len(a) < 3:
        return a
    n = int(np.ceil(3 * sigma))
    k = np.exp(-.5 * (np.arange(-n, n + 1) / sigma) ** 2)
    k /= k.sum()
    N, f = len(a), np.arange(len(a))
    at = (lambda i: i % (N - 1)) if ciclo else (lambda i: np.clip(i, 0, N - 1))
    return sum(w * a[at(f + i)] for i, w in zip(range(-n, n + 1), k))


class Esqueleto:
    """SKL em matrizes: nomes, pais, bind global, FK e volta para TRS local."""

    def __init__(self, caminho):
        self.sk = fm.ler_skl(caminho)
        self.nomes = [o.nome for o in self.sk.ossos]
        self.pai = np.array([o.pai for o in self.sk.ossos])
        self.bind = base_interna(np.array([fm.matriz_do_osso(o) for o in self.sk.ossos]))
        self.inv = np.linalg.inv(self.bind)
        self.infl = self.sk.influencias
        self.ordem, falta = [], set(range(len(self.pai)))
        while falta:
            r = sorted(i for i in falta if self.pai[i] not in falta)
            assert r, 'hierarquia cíclica'
            self.ordem += r
            falta -= set(r)

    def __len__(self):
        return len(self.nomes)

    def id(self, nome):
        """Índice por nome exato (sem diferenciar maiúsculas)."""
        b = [n.lower() for n in self.nomes]
        if nome.lower() not in b:
            raise KeyError(f'osso {nome!r} não existe; use `forja inspecionar --ossos`')
        return b.index(nome.lower())

    def ids(self, padrao):
        import re
        return [i for i, n in enumerate(self.nomes) if re.search(padrao, n, re.I)]

    def descendentes(self, i):
        """i e tudo abaixo dele."""
        r = {i}
        for j in self.ordem:
            if self.pai[j] in r:
                r.add(j)
        return sorted(r)

    def fk(self, T, R, S):
        """TRS local do jogo -> matrizes globais internas (n, J, 4, 4)."""
        W = trs(T, R, S)
        for i in self._niveis()[1:]:                             # uma geração de cada vez: os irmãos numa conta só
            W[:, i] = np.matmul(W[:, self.pai[i]], W[:, i])
        return base_interna(W)

    def _niveis(self):
        """[ossos da raiz, filhos deles, netos...]"""
        if not hasattr(self, 'niveis'):
            f = np.zeros(len(self.pai), int)
            for i in self.ordem:
                f[i] = f[self.pai[i]] + 1 if self.pai[i] >= 0 else 0
            self.niveis = [np.flatnonzero(f == k) for k in range(f.max() + 1)]
        return self.niveis

    def para_local(self, W, base=None, ossos=None):
        """Globais internas -> TRS local do jogo.

        Recalcula em cadeia a partir do que o TRS realmente representa, assim escala
        herdada da Riot não acumula desvio. `base`=(T,R,S) preserva os ossos não listados.
        """
        G = base_jogo(W)
        n = len(G)
        if base is None:
            T, R, S = np.zeros((n, len(self), 3)), np.zeros((n, len(self), 4)), np.ones((n, len(self), 3))
            ossos = range(len(self))
        else:
            T, R, S = (np.array(x, float) for x in base)
        alvo, real = set(ossos), np.zeros_like(G)
        for i in self.ordem:
            P = real[:, self.pai[i]] if self.pai[i] >= 0 else np.tile(np.eye(4), (n, 1, 1))
            if i in alvo:
                some = np.linalg.norm(P[:, :3, :3], axis=1).min(1) < 1e-4            # pai encolhido a zero: o local não importa, fica o da base
                P = np.where(some[:, None, None], np.eye(4), P)
                antes = T[some, i], R[some, i], S[some, i]
                L = np.linalg.inv(P) @ G[:, i]
                T[:, i] = L[:, :3, 3]
                RP, RG = orto(P), orto(G[:, i])
                q = quat(np.swapaxes(RP, -1, -2) @ RG)
                for f in range(1, n):
                    if q[f] @ q[f - 1] < 0:
                        q[f] *= -1
                R[:, i] = q
                S[:, i] = np.linalg.norm(G[:, i, :3, :3], axis=1) / np.maximum(1e-6, np.linalg.norm(P[:, :3, :3], axis=1))
                T[some, i], R[some, i], S[some, i] = antes
                P = real[:, self.pai[i]] if self.pai[i] >= 0 else P
            real[:, i] = P @ trs(T[:, i], R[:, i], S[:, i])
        return T, R, S


def deformar(pos, ossos, pesos, M):
    """Skinning linear em Rust. `M` = globais @ inversa do bind: (J,4,4) ou (quadros,J,4,4)."""
    M = np.asarray(M)
    b = lambda a, t: np.ascontiguousarray(a, t).tobytes()
    r = np.frombuffer(fm.nu.deformar(b(pos, '<f4'), b(ossos, '<i4'), b(pesos, '<f4'), b(M, '<f4'), M.shape[-3]), '<f4')
    return r.reshape(*M.shape[:-3], len(pos), 3)
