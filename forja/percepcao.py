"""A malha desenhada em baixa resolução na câmera do jogo (56 graus, tamanho de tela 1080p): quem ocupa cada pixel da silhueta."""
from pathlib import Path
import numpy as np
from .esqueleto import rot

ALTURA_PX = 64              # o corpo em pé. Zed em 1080p, zoom de jogo: cerca de 75 px na vertical da tela
INCLINA = 56.               # graus da câmera do LoL para baixo
APENDICE, ARMA, CORPO = 1, 2, 0


def tela(P, alt, rumo, inclina=INCLINA):
    """-> (x, y para baixo em px, fundura) no referencial do chão da pessoa"""
    Q = P @ rot((0, 0, 1), rumo).T
    a = np.radians(inclina)
    s = ALTURA_PX / alt
    return Q[..., 0] * s, -(Q[..., 2] * np.cos(a) + Q[..., 1] * np.sin(a)) * s, -Q[..., 1] * np.cos(a) + Q[..., 2] * np.sin(a)


def _casco(m):
    """Área ÷ área do casco convexo: 1 = bloco fechado, baixo = braço e perna separados do corpo."""
    ls = np.flatnonzero(m.any(1))
    if len(ls) < 4:
        return 1.
    e, d = m[ls].argmax(1), m.shape[1] - m[ls][:, ::-1].argmax(1)
    p = [*zip(e.tolist(), ls.tolist()), *zip(d.tolist(), ls.tolist()), (int(e[-1]), int(ls[-1]) + 1), (int(d[-1]), int(ls[-1]) + 1)]
    p.sort()

    def meia(q):
        r = []
        for z in q:
            while len(r) > 1 and (r[-1][0] - r[-2][0]) * (z[1] - r[-2][1]) - (r[-1][1] - r[-2][1]) * (z[0] - r[-2][0]) <= 0:
                r.pop()
            r.append(z)
        return r
    c = np.array(meia(p)[:-1] + meia(p[::-1])[:-1], float)
    return m.sum() / max(abs((c[:, 0] * np.roll(c[:, 1], -1) - c[:, 1] * np.roll(c[:, 0], -1)).sum()) / 2, 1)


def _chao(Lx, Ly, s, rumo, anda):
    """Placas de 1 m no chão, que correm com o personagem: pé que patina aparece."""
    X, Y = np.meshgrid((np.arange(2 * Lx) + .5 - Lx) / s, -(np.arange(2 * Ly) + .5 - Ly * 1.2) / (s * np.sin(np.radians(INCLINA))))
    q = np.stack([X, Y], -1) @ rot((0, 0, 1), rumo)[:2, :2]
    q[..., 1] -= anda
    borda = (np.abs(q - np.round(q)).min(-1) < .025)
    quadro = (np.floor(q).sum(-1) % 2)
    return (np.array([92., 101, 92]) + 7 * quadro[..., None] - 13 * borda[..., None]).reshape(-1, 3)


def _menor(im, lado=512):
    """Textura reduzida por média: do tamanho em que aparece no jogo. Lida inteira, cada pixel sorteava um grão e a prévia saía granulada."""
    while max(im.shape[:2]) > lado:
        im = im[:im.shape[0] // 2 * 2, :im.shape[1] // 2 * 2].astype(float)
        im = (im[::2, ::2] + im[1::2, ::2] + im[::2, 1::2] + im[1::2, 1::2]) / 4
    return im.astype(float)


def _raster(x, y, z, F, extra, L):
    """-> (atributos (L,L,k), triângulo de cada pixel ou -1). Do fundo para a frente: o último a cobrir ganha."""
    from . import forja_nucleo as nu
    ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
    A, dono = nu.rasterizar(ca(np.c_[x / L, y / L]), ca(F, '<i4'), ca(extra), extra.shape[1], L, 0.)
    return np.frombuffer(A, '<f4').reshape(L, L, extra.shape[1]), np.frombuffer(dono, '<i4').reshape(L, L)


def pintar(V, F, M, uv, tex, rumo, px=75, alt=1.85, anda=None, visivel=None, largura=3.6, fundo=None, inclina=INCLINA):
    """O personagem no ângulo e no tamanho do jogo, sem Blender: uma imagem por quadro de V (q,v,3). M: submesh de cada triângulo; visivel (q, submeshes); anda: metros já
    andados em cada quadro (o chão corre). Superfície cheia, no dobro do tamanho e reduzida; luz de cima, contraluz fria e sombra redonda no chão. Não são os materiais do jogo."""
    tex = [_menor(np.asarray(t)) for t in tex]
    larg, alto = int(px * largura) // 2 * 2, int(px * largura * .92) // 2 * 2
    L, s = 2 * larg, 2 * px / alt
    G, sol = rot((0, 0, 1), rumo), np.array([-.32, -.38, .87])
    r = []
    for q, v in enumerate(V):
        f = F if visivel is None else F[visivel[q][M]]
        m = M if visivel is None else M[visivel[q][M]]
        if not len(f):                                                                  # tudo escondido: só o chão
            r.append(_chao(larg, alto, s, rumo, 0).reshape(alto, 2, larg, 2, 3).mean((1, 3)).astype(np.uint8))
            continue
        x, y, z = tela(v, alt, rumo, inclina)
        x, y = x * 2 * px / ALTURA_PX + L / 2, y * 2 * px / ALTURA_PX + 2 * alto * .60
        n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        N = np.stack([np.bincount(f.ravel(), np.repeat(n[:, k], 3), len(v)) for k in range(3)], -1)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        N = N @ G.T
        olho = np.array([0, -np.cos(np.radians(inclina)), np.sin(np.radians(inclina))])
        N *= np.where((N @ olho)[:, None] < 0, -1, 1)
        luz = .60 + .50 * np.clip(N @ sol, 0, 1) + .10 * N[:, 2]
        borda = np.clip(1 - np.abs(N @ olho), 0, 1) ** 3
        o = np.argsort(z[f].mean(1))
        f, m = f[o], m[o]
        A, dono = _raster(x, y, z, f, np.c_[uv, luz, borda], L)
        A, dono = A[:2 * alto], dono[:2 * alto]
        if fundo is None:
            im = _chao(larg, alto, s, rumo, 0 if anda is None else anda[q]).reshape(2 * alto, L, 3).copy()
        else:
            im = np.broadcast_to(np.asarray(fundo,float), (2 * alto,L,3)).copy()
        if inclina:                                                                     # de nível não há chão onde a sombra caia
            w = v[np.unique(f)]
            pe = w[w[:, 2] < .35]                                                            # sombra embaixo de quem pisa
            c = (pe if len(pe) else w)[:, :2].mean(0)
            cx, cy, _ = tela(np.r_[c, 0.], alt, rumo, inclina)
            Y, X = np.mgrid[0:2 * alto, 0:L]
            d = ((X - cx * 2 * px / ALTURA_PX - L / 2) / (.55 * s)) ** 2 + ((Y - cy * 2 * px / ALTURA_PX - 2 * alto * .60) / (.55 * s * np.sin(np.radians(inclina)))) ** 2
            im *= (1 - .42 * np.exp(-1.6 * d))[..., None]
        for k in np.unique(m):
            b, a = np.nonzero((dono >= 0) & (m[dono] == k))
            t, w = tex[k], A[b, a]
            h, l = t.shape[:2]
            im[b, a] = t[(w[:, 1] * h).astype(int) % h, (w[:, 0] * l).astype(int) % l, :3] * w[:, 2:3] + w[:, 3:4] * [26, 40, 66]
        r.append(im.reshape(alto, 2, larg, 2, 3).mean((1, 3)).clip(0, 255).astype(np.uint8))
    return r


def _modelo(proj, versao):
    """'riot', 'nova', a pasta de um pacote construído ou um .fantome -> Modelo"""
    import copy
    from .imagens import Modelo
    if versao in ('riot', 'nova'):
        return Modelo(proj, original=versao == 'riot')
    q = copy.copy(proj)
    from .projeto import abrir_fantome
    q.pacote = abrir_fantome(proj, versao) if str(versao).endswith('.fantome') and Path(versao).is_file() else Path(versao)
    if not q.pacote.is_dir():
        raise SystemExit(f'pacote não encontrado: {versao}')
    q.trabalho = q.pacote.parent / (q.pacote.name + '_previa')
    q.trabalho.mkdir(exist_ok=True)
    return Modelo(q)


# Medido em 41 campeões (golpe) e 29 (corrida) da Riot, 23/12/2026: (p25, p50, p75). A média escondia as duas coisas que a pessoa viu: golpe que não para e corrida sem batida.
POSE_MS, CONTRASTE = (117, 183, 483), (1.51, 1.69, 1.84)
