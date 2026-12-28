"""Pintura por código em cima da pintura da Riot: mapas de posição na UV, rampas, ruído e máscaras.

Imagens em float 0..1, (h, w, 3). Pintar pela POSIÇÃO 3D (e não pela UV) evita costura.
"""
import numpy as np
from .formatos import nu


def _b(a, t='<f4'):
    return np.ascontiguousarray(a, t).tobytes()


def rasterizar(uv, F, atributos, tam, borda=0.):
    """Leva atributos por vértice para a imagem. -> (mapa (tam,tam,k), índice do triângulo ou -1)."""
    A = np.asarray(atributos, float).reshape(len(uv), -1)
    i, d = nu.rasterizar(_b(uv), _b(F, '<i4'), _b(A), A.shape[1], tam, borda)
    return np.frombuffer(i, '<f4').reshape(tam, tam, -1).astype(float), np.frombuffer(d, '<i4').reshape(tam, tam)


def canto_livre(pecas, w, h, tam=1024, folga=.006):
    """Onde cabe uma ilha nova de w por h num atlas já usado, em UV. pecas: [(uv, F)] de TODAS as submalhas que usam a textura, em todos os modelos.
    -> (x0, y0, x1, y1), já com `folga` em volta para o mipmap não misturar, ou None se não couber"""
    cheio = np.zeros((tam, tam), bool)
    for uv, F in pecas:
        u = np.asarray(uv, float)[F]
        u = (u - np.floor(u.min(1, keepdims=True) + 1e-6)).reshape(-1, 2)      # a UV que repete conta no quadro de 0 a 1, face por face
        cheio |= rasterizar(u, np.arange(len(u)).reshape(-1, 3), np.zeros((len(u), 1)), tam, 1.)[1] >= 0
    a, b = (int(np.ceil((x + 2 * folga) * tam)) for x in (h, w))
    soma = np.pad(cheio.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    if a > tam or b > tam:
        return None
    livre = np.argwhere(soma[a:, b:] - soma[:-a, b:] - soma[a:, :-b] + soma[:-a, :-b] == 0)
    if not len(livre):
        return None
    y, x = livre[0] / tam + folga
    return x, y, x + w, y + h


def dilatar(img, m, n=8):
    """Espalha a cor para fora da ilha: sem isso o mipmap puxa fundo para dentro (linha escura)."""
    img, m = img.copy(), m.copy()
    for _ in range(n):
        s, c = np.zeros_like(img), np.zeros(m.shape)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            q = np.roll(m, (dy, dx), (0, 1))
            s += np.roll(img, (dy, dx), (0, 1)) * q[..., None]
            c += q
        novo = ~m & (c > 0)
        img[novo] = s[novo] / c[novo][:, None]
        m |= novo
    return img


def desfocar(a, s):
    a = np.asarray(a, float)
    if s <= 0:
        return a
    return np.frombuffer(nu.desfocar(_b(a), a.shape[1], a[0, 0].size, s), '<f4').reshape(a.shape).astype(float)


def hexa(*c):
    r = np.array([[int(x[i:i + 2], 16) for i in (1, 3, 5)] for x in c]) / 255
    return r[0] if len(c) == 1 else r


def rampa(x, pontos, cores):
    """Mapeia luminância em cor. `cores` em '#rrggbb'."""
    C = hexa(*cores)
    return np.stack([np.interp(x, pontos, C[:, k]) for k in range(3)], -1)


def degrau(x, a, b):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def misturar(a, b, m):
    m = np.asarray(m, float)
    m = m[..., None] if m.ndim == np.ndim(a) - 1 else m
    return a * (1 - m) + b * m


def tela(a, b):
    """Soma de luz que não estoura."""
    return 1 - (1 - np.clip(a, 0, 1)) * (1 - np.clip(b, 0, 1))


def luz(rgb):
    return np.asarray(rgb)[..., :3] @ [.299, .587, .114]


def hsv(rgb):
    """-> matiz (graus), saturação, valor."""
    r, g, b = np.moveaxis(np.asarray(rgb)[..., :3], -1, 0)
    v, c = np.maximum(np.maximum(r, g), b), np.ptp(np.asarray(rgb)[..., :3], -1)
    d = np.maximum(c, 1e-6)
    h = np.where(v == r, (g - b) / d % 6, np.where(v == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    return h, c / np.maximum(v, 1e-6), v


def faixa(h, a, b, suave=12):
    """Peso 0..1 de matizes entre a e b (graus), aceita dar a volta em 360."""
    meio, meia = (a + (b - a) % 360 / 2) % 360, (b - a) % 360 / 2
    return 1 - degrau(np.abs((h - meio + 180) % 360 - 180), meia - suave / 2, meia + suave / 2)


def _hash(i, sem):
    n = (i[..., 0] * 374761393 + i[..., 1] * 668265263 + i[..., 2] * 2147483647 + sem * 1274126177) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffffff) / 0xffffff


def ruido(p, escala=1., oitavas=4, semente=0, cristas=False):
    """Ruído fractal 3D 0..1 na posição p (metros). `cristas` dá veias/raios."""
    p = np.asarray(p)
    return np.frombuffer(nu.ruido(_b(p), escala, oitavas, semente, cristas), '<f4').reshape(p.shape[:-1]).astype(float)


def estrelas(p, celula=.03, densidade=.25, raio=.12, semente=7):
    """Pontos brilhantes no volume: um sorteio por célula."""
    q = np.asarray(p, float) / celula
    i = np.floor(q).astype(np.int64)
    c = np.stack([_hash(i, semente + k) for k in range(3)], -1) * .6 + .2
    b = _hash(i, semente + 9)
    d = np.linalg.norm(q - i - c, axis=-1)
    return (b < densidade) * np.clip(1 - d / (raio * (.5 + b / densidade)), 0, 1)


def tracos(p2, linhas, larguras):
    """Distância a polilinhas 2D: máscara 0..1 de traços que afinam. linhas: [(k,2)], larguras: [(ini, fim)]."""
    m = np.zeros(p2.shape[:-1])
    for L, (wa, wb) in zip(linhas, larguras):
        L = np.asarray(L, float)
        n = len(L) - 1
        for i in range(n):
            a, ab = L[i], L[i + 1] - L[i]
            t = np.clip(((p2 - a) @ ab) / max(1e-12, ab @ ab), 0, 1)
            d = np.linalg.norm(p2 - a - t[..., None] * ab, axis=-1)
            w = wa + (wb - wa) * (i + t) / n
            m = np.maximum(m, 1 - degrau(d, w * .75, w * 1.15 + 1e-6))
    return m


def membro(linha, larguras):
    """Polígono de um traço com quinas vivas: largura em cada ponto (perna, garra, raio, chifre)."""
    L, w = np.asarray(linha, float), np.asarray(larguras, float)
    t = np.diff(L, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.stack([-t[:, 1], t[:, 0]], -1)
    m = np.concatenate([n[:1], n[:-1] + n[1:], n[-1:]])
    m /= np.linalg.norm(m, axis=1, keepdims=True)
    m /= np.maximum(.55, (m * np.concatenate([n[:1], n])).sum(1))[:, None]
    return np.concatenate([L + m * w[:, None], (L - m * w[:, None])[::-1]])


def poligono(p2, pontos, suave=.002):
    """Máscara 0..1 de um polígono 2D, borda nítida de espessura `suave` (mesma unidade de p2)."""
    Q = np.asarray(pontos, float)
    r, forma = np.zeros(p2.shape[:-1]), p2.shape[:-1]
    perto = ((p2 > Q.min(0) - suave) & (p2 < Q.max(0) + suave)).all(-1)
    p = p2[perto]
    d, dentro = np.full(len(p), np.inf), np.zeros(len(p), bool)
    for a, b in zip(Q, np.roll(Q, -1, 0)):
        ab = b - a
        t = np.clip((p - a) @ ab / max(ab @ ab, 1e-12), 0, 1)
        d = np.minimum(d, np.linalg.norm(p - a - t[:, None] * ab, axis=-1))
        if a[1] != b[1]:
            dentro ^= ((p[:, 1] < a[1]) != (p[:, 1] < b[1])) & (p[:, 0] < a[0] + (p[:, 1] - a[1]) * ab[0] / ab[1])
    r[perto] = np.clip(.5 + np.where(dentro, d, -d) / suave, 0, 1)
    return r.reshape(forma)


def relevo(altura, p, n, forca=1., e=.0022):
    """Normal esculpida por uma função de altura em metros: dá profundidade a uma superfície lisa.

    `altura(p)` -> metros. -> (normal com relevo, altura). A luz calculada com ela já sai com ruga e fibra.
    """
    h = altura(p)
    g = np.stack([(altura(p + e * d) - h) / e for d in np.eye(3)], -1)
    g -= n * (g * n).sum(-1, keepdims=True)
    m = n - forca * g
    return m / np.maximum(1e-9, np.linalg.norm(m, axis=-1, keepdims=True)), h


def veias(f, raizes, passo=.011, tremor=.55, ramifica=.17, semente=0):
    """Raios que crescem grudados na superfície f=0 e se dividem. raizes: [(ponto, direção, comprimento, largura)].

    -> segmentos (k, 8): a(3), b(3), largura em a, largura em b
    """
    g = np.random.default_rng(semente)
    un = lambda v: v / np.maximum(1e-9, np.linalg.norm(v, axis=-1, keepdims=True))
    p, d, C, w = (np.array([np.atleast_1d(np.asarray(r[i], float)) for r in raizes]) for i in range(4))
    d, C, w, falta, r = un(d), C[:, 0], w[:, 0], C[:, 0].copy(), []

    def normal(q):
        e = .003
        return un(np.stack([f(q + e * a) - f(q - e * a) for a in np.eye(3)], -1))
    for _ in range(3):
        p = p - normal(p) * f(p)[:, None]
    eixo = d.copy()
    while len(p):
        n = normal(p)
        v = un(.62 * eixo + .38 * d + tremor * g.normal(size=d.shape))
        v = un(v - n * (v * n).sum(-1, keepdims=True))
        q = p + v * passo * g.uniform(.7, 1.6, (len(p), 1))
        q = q - normal(q) * f(q)[:, None]
        resta = falta - np.linalg.norm(q - p, axis=1)
        a, b = w * np.sqrt(np.clip(falta / C, 0, 1)), w * np.sqrt(np.clip(resta / C, 0, 1))
        r.append(np.c_[p, q, a, b])
        div = (g.random(len(p)) < ramifica) & (resta > .25 * C) & (w > .0009)
        lado = un(eixo + np.where(g.random((len(p), 1)) < .5, -1, 1) * np.cross(n, eixo) * g.uniform(.6, 1.2, (len(p), 1)))
        vivo = resta > 0
        p = np.r_[q[vivo], q[div]]
        d = np.r_[v[vivo], lado[div]]
        eixo = np.r_[un(eixo[vivo] - n[vivo] * (eixo[vivo] * n[vivo]).sum(-1, keepdims=True)), lado[div]]
        C, falta, w = np.r_[C[vivo], resta[div] * .7], np.r_[resta[vivo], resta[div] * .7], np.r_[w[vivo], b[div] * .72]
    return np.concatenate(r)


def distancia_segmentos(p, seg, alcance=.02):
    """Distância de cada ponto ao segmento mais próximo, já dividida pela largura dele (inf se longe). p (n,3)."""
    c = np.floor(p / alcance).astype(np.int64) + 512
    chave = c[:, 0] << 40 | c[:, 1] << 20 | c[:, 2]
    o = np.argsort(chave)
    ord_ = chave[o]
    r = np.full(len(p), np.inf)
    viz = np.stack(np.meshgrid(*[[-1, 0, 1]] * 3, indexing='ij'), -1).reshape(-1, 3)
    for s in seg:
        a, ab = s[:3], s[3:6] - s[:3]
        k = np.floor((a + ab / 2) / alcance).astype(np.int64) + 512 + viz
        k = k[:, 0] << 40 | k[:, 1] << 20 | k[:, 2]
        i = np.concatenate([o[x:y] for x, y in zip(np.searchsorted(ord_, k), np.searchsorted(ord_, k, 'right')) if y > x] or [o[:0]])
        if len(i):
            t = np.clip((p[i] - a) @ ab / max(1e-12, ab @ ab), 0, 1)
            d = np.linalg.norm(p[i] - a - t[:, None] * ab, axis=1) / (s[6] + (s[7] - s[6]) * t + 2e-4)
            r[i] = np.minimum(r[i], d)
    return r
