"""O que o motor faz e não está nos arquivos, medido em vídeo de jogo real: giro do modelo, mistura, cadência.

Análise por síntese: o campeão do arquivo (malha, pintura e .anm) é desenhado na câmera do jogo, por cima do fundo do próprio vídeo, e procura-se a pose (posição no chão, rumo, fase do
clipe, peso da mistura) que melhor explica cada quadro. Precisa de câmera parada. Roda no ambiente separado, com OpenCV e SciPy (o da ferramenta só tem numpy e pillow):
    uv venv .cache/base/video/.venv && uv pip install --python .cache/base/video/.venv/bin/python numpy pillow opencv-python-headless scipy numba yt-dlp
    RAYON_NUM_THREADS=1 PYTHONPATH=. nice -n 15 .cache/base/video/.venv/bin/python -m forja.base.video --ajuda
"""
import os
for _v in ('RAYON_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'NUMBA_NUM_THREADS'):
    os.environ.setdefault(_v, '1')
import json
import tempfile
from pathlib import Path
import numpy as np
from . import BASE, LOCAL
from .. import formatos as fm
from numba import njit
from ..esqueleto import Esqueleto, deformar, para_interno

PASTA = LOCAL / 'video'


# ------------------------------------------------------------------------------------------------------------------ o boneco dos arquivos
def slerp(a, b, u):
    c = (a * b).sum(-1, keepdims=True)
    b, c = np.where(c < 0, -b, b), np.minimum(np.abs(c), 1)
    w = np.arccos(c)
    s = np.maximum(np.sin(w), 1e-6)
    q = np.where(w < 1e-3, a + (b - a) * u, (np.sin((1 - u) * w) * a + np.sin(u * w) * b) / s)
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def vezes(a, b):
    from ..virada import _vezes
    return _vezes(a, b)


def _amostras(mat):
    """{nome da amostra em minúsculas: textura} de um StaticMaterialDef."""
    r = {}
    for f in fm.percorrer(mat):
        if f.hash == fm.H('samplerValues'):
            for s in f.dado:
                x = {c.hash: c.dado for c in s.dado}
                n, t = x.get(fm.H('textureName')), x.get(fm.H('texturePath'))
                if n and t:
                    r[str(n).lower()] = t
    return r


def _pintura(mat, padrao):
    """Textura da superfície num material. Se a `texture` da skin está entre as amostras, é ela: no Zed 58 a Diffuse_Texture é só a camada de brilho e a pintura é a Main_Texture."""
    r = _amostras(mat)
    k = lambda t: t if isinstance(t, int) else fm.hash_caminho(t.lower())
    for n, t in r.items():
        if padrao and k(t) == k(padrao) and 'mask' not in n:
            return t
    return next((t for c in ('main_tex', 'maintex', 'diffuse', 'albedo', 'base_color', 'basecolor') for n, t in r.items() if c in n and 'mask' not in n), None)


class Boneco:
    """Malha, pintura e clipes de uma skin instalada. clipe(nome) aceita nome do grafo ou do arquivo. `avisos`: peças sem textura (cor neutra) ou que o jogo não desenha.
    sem: peças a mais para esconder. Cor de vértice não é usada (nenhuma skin medida tem)."""

    def __init__(self, ch, sk=0, lado=512, sem=()):
        from ..estudo import campeoes, grafo_de, nome, nomes_anm, arquivo_do
        self.ch, self.sk, self.avisos = ch, sk, []
        self.w = w = fm.Wad(campeoes()[ch])
        b = fm.Bin(w.ler(f'data/characters/{ch}/skins/skin{sk}.bin'))
        p = next(f for x in b.entradas for f in fm.percorrer(x) if f.hash == fm.H('skinMeshProperties'))
        with tempfile.TemporaryDirectory(prefix='video_') as d:
            a = Path(d) / 'a'
            a.write_bytes(self._pega(fm.valor(p, 'skeleton')))
            self.E = Esqueleto(a)
        m = fm.ler_skn(self._pega(fm.valor(p, 'simpleSkin')))
        self.escala = float(fm.valor(p, 'skinScale') or 1.)
        fora = {x.lower() for x in (fm.valor(p, 'initialSubmeshToHide') or '').replace(',', ' ').split()} | {x.lower() for x in sem}
        v = m['v']
        W = v['w'].astype(float)
        mats, padrao = {e.hash: e for e in b.entradas}, fm.valor(p, 'texture')
        base = (_pintura(mats[fm.valor(p, 'Material')], padrao) if fm.valor(p, 'Material') in mats else None) or padrao
        pint = {}
        for o in fm.valor(p, 'materialOverride', []) or []:
            t, mt = fm.valor(o, 'texture'), fm.valor(o, 'Material')
            pint[str(fm.valor(o, 'submesh')).lower()] = t or (_pintura(mats[mt], padrao) if mt in mats else None)
        F, M, self.tex, self.subs = [], [], [], []
        for s, v0, nv, i0, ni in m['subs']:
            if s.lower() in fora:
                continue
            f = m['idx'][i0:i0 + ni].reshape(-1, 3).astype(int)
            try:
                t = self._tex(pint.get(s.lower(), base) or base, lado)
            except (KeyError, ValueError, AttributeError) as x:
                self.avisos.append(f'{s}: sem textura ({type(x).__name__}), cor neutra')
                t = np.full((4, 4, 4), 128., 'f4')
                t[..., 3] = 255
            u = v['uv'][np.unique(f)].astype(float)
            if (t[(u[:, 1] * t.shape[0]).astype(int) % t.shape[0], (u[:, 0] * t.shape[1]).astype(int) % t.shape[1], 3] < 128).all():
                self.avisos.append(f'{s}: textura toda transparente, o jogo não a desenha')
                continue
            F.append(f)
            M.append(np.full(len(f), len(self.tex)))
            self.tex.append(t)
            self.subs.append(s)
        F, self.M = np.concatenate(F), np.concatenate(M).astype('i4')
        usa = np.unique(F)
        novo = np.full(len(v), -1)
        novo[usa] = np.arange(len(usa))
        self.F, self.pos, self.uv = novo[F].astype('i4'), para_interno(v['p'])[usa], v['uv'].astype('f4')[usa]
        self.ossos, self.pesos = np.where(W > 0, self.E.infl[v['b']], 0)[usa], W[usa]
        T = max(max(t.shape[:2]) for t in self.tex)
        self.atlas, self.tam = np.zeros((len(self.tex), T, T, 4), 'f4'), np.array([t.shape[:2] for t in self.tex], 'i4')
        for k, t in enumerate(self.tex):
            self.atlas[k, :t.shape[0], :t.shape[1]] = t
        self.clipes, ent = grafo_de(w, ch, sk) or grafo_de(w, ch, 0)
        self.arq = {}
        for h, c in self.clipes.items():
            f = arquivo_do(c)
            if f is not None:
                n = nomes_anm().get(f if isinstance(f, int) else fm.hash_caminho(f.lower()))
                self.arq[nome(h)] = (f, n[2] if n else str(f), fm.valor(c, 'mTickDuration'))
        self._c, self._v = {}, {}

    def _pega(self, rel):
        return self.w.ler(rel if isinstance(rel, int) else rel.lower())

    def _tex(self, rel, lado):
        """RGBA reduzida por média até `lado`."""
        with tempfile.TemporaryDirectory(prefix='video_') as d:
            a = Path(d) / 'a.tex'
            a.write_bytes(self._pega(rel))
            t = np.asarray(fm.ler_tex(a)).astype('f4')
        if t.shape[-1] == 3:
            t = np.concatenate([t, np.full((*t.shape[:2], 1), 255, 'f4')], -1)
        while max(t.shape[:2]) > lado and min(t.shape[:2]) > 1:
            t = (t[::2, ::2] + t[1::2, ::2] + t[::2, 1::2] + t[1::2, 1::2]) / 4
        return t

    def clipe(self, n):
        """-> (T, R, S locais, quadros por segundo no jogo): mTickDuration do grafo manda sobre o fps do arquivo."""
        if n not in self._c:
            f, _, tick = self.arq[n] if n in self.arq else next(x for x in self.arq.values() if x[1] == n)
            with tempfile.TemporaryDirectory(prefix='video_') as d:
                a = Path(d) / 'a.anm'
                a.write_bytes(self._pega(f))
                T, R, S, fps, _ = fm.ler_anm(a, self.E.sk)
            self._c[n] = T, R, S, (1 / tick if tick else fps)
        return self._c[n]

    def local(self, n, t, ciclo=True):
        """Pose local do clipe no quadro t (fração vale: slerp entre vizinhos)."""
        T, R, S, _ = self.clipe(n)
        N = len(T)
        t = t % max(1, N - 1) if ciclo else float(np.clip(t, 0, N - 1))
        i = min(int(t), N - 1)
        j, u = min(i + 1, N - 1), t - i
        return T[i] * (1 - u) + T[j] * u, slerp(R[i], R[j], u), S[i] * (1 - u) + S[j] * u

    def malha(self, loc, soma=None, giro=()):
        """Vértices (v,3) numa pose local. soma: diferença aditiva (quaternions); giro: [(osso, graus em volta do eixo vertical)] aplicado do osso para baixo."""
        T, R, S = loc
        if soma is not None:
            R = vezes(R, soma)
        W = self.E.fk(T[None], R[None], S[None])[0]
        for osso, g in giro:
            i = osso if isinstance(osso, int) else self.E.id(osso)
            from ..esqueleto import em_torno, rot
            M = em_torno(rot((0, 0, 1), g), W[i, :3, 3])
            d = self.E.descendentes(i)
            W[d] = M @ W[d]
        return deformar(self.pos, self.ossos, self.pesos, W @ self.E.inv).astype('f4') * self.escala

    def quadro(self, n, t, passos=4):
        """Vértices do clipe em ciclo, de uma tabela com `passos` poses por quadro."""
        N = max(1, len(self.clipe(n)[0]) - 1) * passos
        if n not in self._v:
            self._v[n] = np.array([self.malha(self.local(n, k / passos)) for k in range(N)], 'f4')
        return self._v[n][int(round(t * passos)) % N]


# ------------------------------------------------------------------------------------------------------------------ a câmera do jogo
class Camera:
    """Perspectiva do LoL: inclinação `graus` para baixo, campo vertical de 40 graus (f em px), D metros até o ponto do chão no centro da tela. Chão: x para a direita, y para longe."""

    def __init__(self, f, cx, cy, D, graus=56.):
        self.f, self.cx, self.cy, self.D, self.graus = f, cx, cy, D, graus
        self.c, self.s = np.cos(np.radians(graus)), np.sin(np.radians(graus))

    def tela(self, P):
        z = self.D - (-P[..., 1] * self.c + P[..., 2] * self.s)
        return self.cx + self.f * P[..., 0] / z, self.cy - self.f * (P[..., 2] * self.c + P[..., 1] * self.s) / z, -z

    def chao(self, u, v, h=0.):
        """Pixel -> ponto do plano de altura h."""
        a, b = (np.asarray(u, float) - self.cx) / self.f, -(np.asarray(v, float) - self.cy) / self.f
        # b z = h c + y s ; z = D + y c - h s
        y = (b * (self.D - h * self.s) - h * self.c) / (self.s - b * self.c)
        return a * (self.D + y * self.c - h * self.s), y


def no_chao(V, x, y, rumo):
    a = np.radians(rumo)
    c, s = np.cos(a), np.sin(a)
    return np.stack([c * V[..., 0] - s * V[..., 1] + x, s * V[..., 0] + c * V[..., 1] + y, V[..., 2]], -1)

@njit(cache=True, fastmath=True)
def _triangulos(X, Y, Z, P, F, M, uv, atlas, tam, G, L, sol):
    """Superfície cheia, buffer de profundidade, recorte por alfa e luz suave. -> (cor (L,L,3), coberto (L,L))"""
    N = np.zeros((len(P), 3), np.float32)
    for t in range(len(F)):
        a, b, c = F[t]
        ux, uy, uz = P[b, 0] - P[a, 0], P[b, 1] - P[a, 1], P[b, 2] - P[a, 2]
        wx, wy, wz = P[c, 0] - P[a, 0], P[c, 1] - P[a, 1], P[c, 2] - P[a, 2]
        n = (uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx)
        for i in (a, b, c):
            for k in range(3):
                N[i, k] += n[k]
    luz = np.empty(len(P), np.float32)
    for i in range(len(P)):
        r = 1 / max((N[i, 0] ** 2 + N[i, 1] ** 2 + N[i, 2] ** 2) ** .5, 1e-12)
        luz[i] = .72 + .42 * abs(N[i, 0] * sol[0] + N[i, 1] * sol[1] + N[i, 2] * sol[2]) * r
    im, zb, a_ = np.zeros((L, L, 3), np.float32), np.full((L, L), np.float32(-1e9)), np.zeros((L, L), np.float32)
    for t in range(len(F)):
        a, b, c = F[t]
        d = (X[b] - X[a]) * (Y[c] - Y[a]) - (X[c] - X[a]) * (Y[b] - Y[a])
        if abs(d) < 1e-6:
            continue
        x0, x1 = max(int(np.ceil(min(X[a], X[b], X[c]) - .5)), 0), min(int(np.floor(max(X[a], X[b], X[c]) - .5)), L - 1)
        y0, y1 = max(int(np.ceil(min(Y[a], Y[b], Y[c]) - .5)), 0), min(int(np.floor(max(Y[a], Y[b], Y[c]) - .5)), L - 1)
        m = M[t]
        h, l = tam[m, 0], tam[m, 1]
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                w1 = ((x + .5 - X[a]) * (Y[c] - Y[a]) - (X[c] - X[a]) * (y + .5 - Y[a])) / d
                w2 = ((X[b] - X[a]) * (y + .5 - Y[a]) - (x + .5 - X[a]) * (Y[b] - Y[a])) / d
                w0 = 1 - w1 - w2
                if w0 < -1e-4 or w1 < -1e-4 or w2 < -1e-4:
                    continue
                z = w0 * Z[a] + w1 * Z[b] + w2 * Z[c]
                if z <= zb[y, x]:
                    continue
                i = int(np.floor((w0 * uv[a, 1] + w1 * uv[b, 1] + w2 * uv[c, 1]) * h)) % h
                j = int(np.floor((w0 * uv[a, 0] + w1 * uv[b, 0] + w2 * uv[c, 0]) * l)) % l
                if atlas[m, i, j, 3] < 128:
                    continue
                zb[y, x] = z
                a_[y, x] = 1
                g = w0 * luz[a] + w1 * luz[b] + w2 * luz[c]
                for k in range(3):
                    im[y, x, k] = min(max(atlas[m, i, j, k] * g * G[0, k] + G[1, k], 0), 255)
    return im, a_

@njit(cache=True, fastmath=True)
def _metade(im, a):
    """Reduz à metade por média ponderada pela cobertura."""
    L = len(a) // 2
    r, c = np.zeros((L, L, 3), np.float32), np.zeros((L, L), np.float32)
    for y in range(L):
        for x in range(L):
            s = a[2 * y, 2 * x] + a[2 * y + 1, 2 * x] + a[2 * y, 2 * x + 1] + a[2 * y + 1, 2 * x + 1]
            if s > 0:
                c[y, x] = s / 4
                for k in range(3):
                    r[y, x, k] = (im[2 * y, 2 * x, k] * a[2 * y, 2 * x] + im[2 * y + 1, 2 * x, k] * a[2 * y + 1, 2 * x] + im[2 * y, 2 * x + 1, k] * a[2 * y, 2 * x + 1]
                                  + im[2 * y + 1, 2 * x + 1, k] * a[2 * y + 1, 2 * x + 1]) / s
    return r, c

@njit(cache=True, fastmath=True)
def _grosso(V, F, M, uv, atlas, tam, G, L, rumos, X0, Y0, cam, u0, v0, k):
    """Uma pose em todos os rumos, um ponto por célula, sem luz: rápido, só para a busca grossa. -> (cobertura (R,L*L), cor (R,L*L,3))"""
    R = len(rumos)
    A, C = np.zeros((R, L * L), np.float32), np.zeros((R, L * L, 3), np.float32)
    f, cx, cy, D, ci, si = cam
    X, Y, Z = np.empty(len(V), np.float32), np.empty(len(V), np.float32), np.empty(len(V), np.float32)
    zb = np.empty(L * L, np.float32)
    for r in range(R):
        c, s = np.cos(rumos[r]), np.sin(rumos[r])
        for i in range(len(V)):
            x, y, z = c * V[i, 0] - s * V[i, 1] + X0, s * V[i, 0] + c * V[i, 1] + Y0, V[i, 2]
            d = D + y * ci - z * si
            X[i], Y[i], Z[i] = (cx + f * x / d - u0) / k, (cy - f * (z * ci + y * si) / d - v0) / k, -d
        zb[:] = -1e9
        for t in range(len(F)):
            a, b, e = F[t]
            x0, x1 = max(int(np.ceil(min(X[a], X[b], X[e]) - .5)), 0), min(int(np.floor(max(X[a], X[b], X[e]) - .5)), L - 1)
            y0, y1 = max(int(np.ceil(min(Y[a], Y[b], Y[e]) - .5)), 0), min(int(np.floor(max(Y[a], Y[b], Y[e]) - .5)), L - 1)
            if x0 > x1 or y0 > y1:
                continue
            d = (X[b] - X[a]) * (Y[e] - Y[a]) - (X[e] - X[a]) * (Y[b] - Y[a])
            if abs(d) < 1e-6:
                continue
            m = M[t]
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    w1 = ((x + .5 - X[a]) * (Y[e] - Y[a]) - (X[e] - X[a]) * (y + .5 - Y[a])) / d
                    w2 = ((X[b] - X[a]) * (y + .5 - Y[a]) - (x + .5 - X[a]) * (Y[b] - Y[a])) / d
                    w0 = 1 - w1 - w2
                    if w0 < -1e-4 or w1 < -1e-4 or w2 < -1e-4:
                        continue
                    z, q = w0 * Z[a] + w1 * Z[b] + w2 * Z[e], y * L + x
                    if z <= zb[q]:
                        continue
                    i = int(np.floor((w0 * uv[a, 1] + w1 * uv[b, 1] + w2 * uv[e, 1]) * tam[m, 0])) % tam[m, 0]
                    j = int(np.floor((w0 * uv[a, 0] + w1 * uv[b, 0] + w2 * uv[e, 0]) * tam[m, 1])) % tam[m, 1]
                    if atlas[m, i, j, 3] < 128:
                        continue
                    zb[q] = z
                    A[r, q] = 1
                    for n in range(3):
                        C[r, q, n] = min(max(atlas[m, i, j, n] * G[0, n] + G[1, n], 0), 255)
    return A, C

NEUTRO = np.array([[1, 1, 1], [0, 0, 0]], 'f4')
SOL = np.array([-.32, -.38, .87], 'f4')


def desenhar(cam, b, P, caixa, ganho=NEUTRO):
    """O boneco `b` com os vértices P (já no chão). -> (cor (L,L,3), cobertura 0..1 (L,L)) na janela caixa = (u0, v0, L, passo): `passo` px do vídeo por ponto. Feito no dobro e reduzido."""
    u0, v0, L, k = caixa
    x, y, z = cam.tela(P)
    f = lambda q: np.ascontiguousarray(q, 'f4')
    return _metade(*_triangulos(f((x - u0) / k * 2), f((y - v0) / k * 2), f(z), f(P), b.F, b.M, b.uv, b.atlas, b.tam, f(ganho), 2 * L, SOL))


def folha(pares, saida, px=260, rumos=tuple(range(0, 360, 45))):
    """Uma linha por (Boneco, clipe), uma coluna por rumo, na câmera do jogo. A célula é medida em todos os quadros e rumos: nada fica cortado."""
    from PIL import Image, ImageDraw
    cam, linhas = Camera(1484, 0, 0, 14.5), []
    for b, c in pares:
        N = len(b.clipe(c)[0]) - 1
        q = np.linspace(0, N, len(rumos), endpoint=False)
        cx = [cam.tela(no_chao(b.quadro(c, t, 1), 0, 0, g))[:2] for t in np.linspace(0, N, min(N, 24), endpoint=False).astype(int) for g in range(0, 360, 30)]
        x, y = np.array([(u.min(), u.max()) for u, _ in cx]), np.array([(v.min(), v.max()) for _, v in cx])
        x0, x1, y0, y1 = x[:, 0].min(), x[:, 1].max(), y[:, 0].min(), y[:, 1].max()
        lado = max(x1 - x0, y1 - y0) * 1.06
        k = lado / px
        lin = []
        for t, g in zip(q, rumos):
            i, a = desenhar(cam, b, no_chao(b.quadro(c, t, 1), 0, 0, g), ((x0 + x1) / 2 - lado / 2, (y0 + y1) / 2 - lado / 2, px, k))
            lin.append(i * a[..., None] + 92 * (1 - a[..., None]))
        lin = Image.fromarray(np.hstack(lin).clip(0, 255).astype('u1'))
        ImageDraw.Draw(lin).text((4, 3), f'{b.ch} {b.sk} {c}', fill=(255, 255, 255))
        linhas.append(np.array(lin))
    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.vstack(linhas)).save(saida)


# ------------------------------------------------------------------------------------------------------------------ o vídeo
class Trecho:
    """Um pedaço de vídeo com a câmera parada: fundo (mediana) e janelas em volta do campeão. t0, t1 em segundos do arquivo; k: pixels do vídeo por pixel guardado."""

    def __init__(self, arq, t0=0., t1=None, k=2, amostras=61, fundo=None):
        import cv2
        self.arq, self.k = str(arq), k
        c = cv2.VideoCapture(self.arq)
        self.fps = c.get(cv2.CAP_PROP_FPS)
        n = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
        self.larg, self.alto = int(c.get(3)), int(c.get(4))
        self.q0, self.q1 = int(round(t0 * self.fps)), min(n, int(round((t1 if t1 is not None else 1e9) * self.fps)))
        g = PASTA / f'fundo_{Path(arq).stem}_{t0:g}_{t1 or 0:g}_{k}.npy'
        if fundo is None and g.exists():
            fundo = np.load(g).astype('f4')
        if fundo is None:
            quais = np.linspace(self.q0, self.q1 - 1, amostras).astype(int)
            L = []
            for q in quais:
                c.set(cv2.CAP_PROP_POS_FRAMES, int(q))
                ok, im = c.read()
                if ok:
                    L.append(self._menor(im))
            fundo = np.median(np.array(L), 0).astype('f4')
            np.save(g, fundo.astype('u1'))
        self.fundo = fundo
        c.release()

    def _menor(self, im):
        import cv2
        im = im[..., ::-1]
        return im if self.k == 1 else cv2.resize(im, (self.larg // self.k, self.alto // self.k), interpolation=cv2.INTER_AREA)

    def quadros(self, passo=1):
        """gera (número do quadro, imagem reduzida RGB)"""
        import cv2
        c = cv2.VideoCapture(self.arq)
        c.set(cv2.CAP_PROP_POS_FRAMES, self.q0)
        for q in range(self.q0, self.q1):
            ok, im = c.read()
            if not ok:
                break
            if (q - self.q0) % passo == 0:
                yield q, self._menor(im)
        c.release()


def frente(I, B, tol=26.):
    """0 a 1: o quanto cada pixel NÃO é o chão do fundo, nem o chão na sombra (o fundo multiplicado por 0,4 a 1,05)."""
    I, B = I.astype('f4'), B.astype('f4')
    s = np.clip((I * B).sum(-1) / np.maximum((B * B).sum(-1), 1), .4, 1.05)[..., None]
    return np.clip(np.abs(I - s * B).sum(-1) / tol - .35, 0, 1)


# ------------------------------------------------------------------------------------------------------------------ casar a pose com o quadro
ACHOU = 1.                              # custo abaixo do qual a pose é aceita
FORA, COR, SIGMA = .7, .5, 60.          # pesos: mancha sem boneco, erro de cor; a cor conta até SIGMA níveis de diferença


def recorte(T, I, u, v, L, passo):
    """Janela L x L centrada no pixel (u, v) do vídeo, com `passo` px por ponto. -> (imagem, frente, caixa)"""
    import cv2
    s = passo / T.k
    u0, v0 = u - L * passo / 2, v - L * passo / 2
    B, (ox, oy) = T.fundo, (0, 0)
    if isinstance(I, tuple):                                                     # janela guardada: (imagem, coluna, linha) no quadro reduzido
        I, ox, oy = I
        B = B[oy:oy + I.shape[0], ox:ox + I.shape[1]]
    m = np.array([[s, 0, u0 / T.k - ox + s / 2 - .5], [0, s, v0 / T.k - oy + s / 2 - .5]], 'f4')
    n = max(1, int(round(s)))
    if n > 1:                                                                    # média de área: o serrilhado do ponto a ponto dá tranco no ajuste
        m2 = np.array([[1, 0, u0 / T.k - ox], [0, 1, v0 / T.k - oy]], 'f4')
        f = lambda X: cv2.resize(cv2.warpAffine(X, m2, (int(L * s), int(L * s)), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE), (L, L), interpolation=cv2.INTER_AREA)
    else:
        f = lambda X: cv2.warpAffine(X, m, (L, L), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    i, b = f(I.astype('f4')), f(B.astype('f4'))
    return i, frente(i, b), (u0, v0, L, passo)


def custo(cor, a, i, m):
    e = np.minimum(np.abs(i - cor).sum(-1) / 3 / SIGMA, 1)
    return float((a * (1 - m + COR * e)).sum() + FORA * ((1 - a) * m).sum()) / max(float(a.sum()) + float(m.sum()), 1.) * 2


class Casador:
    """Procura a pose que explica um quadro. poses: {nome: (função quadro->pontos, duração em quadros)}"""

    def __init__(self, cam, boneco, poses, passo_g=6, L_g=40, fases=12, rumos=24):
        self.cam, self.b, self.poses = cam, boneco, poses
        self.passo_g, self.L_g, self.rumos = passo_g, L_g, np.arange(rumos) * 360. / rumos
        self.lista = [(n, q) for n, (f, d) in poses.items() for q in np.arange(max(1, int(min(fases if not isinstance(fases, dict) else fases[n], d)))) * d / max(1, int(min(fases if not isinstance(fases, dict) else fases[n], d)))]
        self.ganho = np.array([[1., 1, 1], [0, 0, 0]])
        self._t = {}

    def gabaritos(self, x, y):
        """Desenhos de todas as poses e rumos na região (células de 3 m) do ponto (x, y) do chão."""
        cel = (round(x / 3), round(y / 3))
        if cel not in self._t:
            if len(self._t) > 9:
                self._t.pop(next(iter(self._t)))
            X, Y = cel[0] * 3., cel[1] * 3.
            u, v, _ = self.cam.tela(np.array([X, Y, 1.]))
            L, k = self.L_g, self.passo_g
            A, C, c = [], [], self.cam
            for n, q in self.lista:
                a_, c_ = _grosso(np.ascontiguousarray(self.poses[n][0](q), 'f4'), self.b.F, self.b.M, self.b.uv, self.b.atlas, self.b.tam, np.asarray(self.ganho, 'f4'), L, np.radians(self.rumos), X, Y,
                                 (c.f, c.cx, c.cy, c.D, c.c, c.s), u - L * k / 2, v - L * k / 2, k)
                A.append(a_)
                C.append(c_)
            A, C = np.array(A), np.array(C)
            A, C = A.reshape(-1, L * L), C.reshape(-1, L * L, 3)
            l = COR / SIGMA ** 2 / 3
            self._t[cel] = A, (C.transpose(0, 2, 1) * A[:, None]).reshape(len(A), -1), l * ((C ** 2).sum(-1) * A).sum(1), A.sum(1)
        return self._t[cel]

    def grosso(self, T, I, x, y, folga=5, melhores=6):
        """-> [(custo, x, y, rumo, nome, fase)] a partir de um palpite do lugar no chão."""
        A, AC, C2, n = self.gabaritos(x, y)
        L, k = self.L_g, self.passo_g
        u, v, _ = self.cam.tela(np.array([x, y, 1.]))
        G = L + 2 * folga
        i, m, _ = recorte(T, I, u, v, G, k)
        l = COR / SIGMA ** 2 / 3
        des = [(a, b) for a in range(2 * folga + 1) for b in range(2 * folga + 1)]
        jan = lambda X: np.stack([X[b:b + L, a:a + L] for a, b in des])
        f = jan(1 - m - FORA * m + np.minimum(l * (i ** 2).sum(-1), 40)).reshape(len(des), -1)
        z = jan(i).transpose(0, 3, 1, 2).reshape(len(des), -1)
        s = A @ f.T - 2 * l * (AC @ z.T) + C2[:, None] + FORA * m.sum()
        s = 2 * s / np.maximum(n + m.sum(), 1)[:, None]
        r, o = [], np.argsort(s, None)[:400]
        for q in o:
            t, d = np.unravel_index(q, s.shape)
            a, b = des[d]
            X, Y = self.cam.chao(u + (a - folga) * k, v + (b - folga) * k, 1.)
            nome, fase = self.lista[t // len(self.rumos)]
            g = self.rumos[t % len(self.rumos)]
            if all(nome != w[4] or abs((g - w[3] + 180) % 360 - 180) > 25 or abs(fase - w[5]) > .15 * self.poses[nome][1] for w in r):
                r.append((float(s[t, d]), float(X), float(Y), float(g), nome, float(fase)))
            if len(r) == melhores:
                break
        return r

    def avaliar(self, i, m, caixa, P, x, y, g):
        c, a = desenhar(self.cam, self.b, no_chao(P, x, y, g), caixa, self.ganho)
        return custo(c, a, i, m)

    def fino(self, T, I, x, y, g, nome, fase, passo=3, L=100, voltas=70, abre=(.08, .08, 8., 1.), extra=None):
        """Nelder-Mead em (x, y, rumo, fase). -> (custo, x, y, rumo, fase)"""
        from scipy.optimize import minimize
        u, v, _ = self.cam.tela(np.array([x, y, 1.]))
        i, m, cx = recorte(T, I, u, v, L, passo)
        f, e = self.poses[nome][0], np.array(abre)
        p0 = np.array([x, y, g, fase])

        def J(q):
            p = p0 + q * e
            return self.avaliar(i, m, cx, f(p[3]), p[0], p[1], p[2])
        n = 4
        s = np.vstack([np.zeros(n), np.eye(n)])
        r = minimize(J, np.zeros(n), method='Nelder-Mead', options=dict(maxfev=voltas, initial_simplex=s, xatol=.02, fatol=1e-4))
        p = p0 + r.x * e
        return (float(r.fun), *map(float, p))

    def aprender_cor(self, T, amostras):
        """amostras: [(I, x, y, rumo, nome, fase)] bem casadas -> ganho e base por canal, por mínimos quadrados robustos."""
        a_, b_ = [], []
        for I, x, y, g, nome, fase in amostras:
            u, v, _ = self.cam.tela(np.array([x, y, 1.]))
            i, m, cx = recorte(T, I, u, v, 100, 3)
            c, a = desenhar(self.cam, self.b, no_chao(self.poses[nome][0](fase), x, y, g), cx)
            a = (a > .99) & (m > .5)
            a_.append(c[a])
            b_.append(i[a])
        a_, b_ = np.concatenate(a_), np.concatenate(b_)
        r = np.array([[1., 1, 1], [0, 0, 0]])
        for k in range(3):
            w = np.ones(len(a_))
            for _ in range(8):
                X = np.c_[a_[:, k], np.ones(len(a_))]
                s = np.linalg.lstsq(X * w[:, None], b_[:, k] * w, rcond=None)[0]
                w = 1 / np.sqrt(1 + ((X @ s - b_[:, k]) / 25) ** 2)
            r[:, k] = s
        self.ganho = r
        self._t = {}
        return r


def dif(a, b):
    """Diferença de ângulos em graus, de -180 a 180."""
    return (np.asarray(a) - b + 180) % 360 - 180


def achar(T, C, I, n=6):
    """Onde está o campeão num quadro, sem palpite: testa as maiores manchas da frente. -> (custo, x, y)"""
    import cv2
    F = frente(I, T.fundo)
    t = int(150 / T.k)
    F = cv2.boxFilter(F, -1, (t, t))
    r = []
    for _ in range(n):
        v, u = np.unravel_index(F.argmax(), F.shape)
        F[max(0, v - t // 2):v + t // 2, max(0, u - t // 2):u + t // 2] = 0
        x, y = C.cam.chao(u * T.k, v * T.k, 1.)
        r.append(C.grosso(T, I, x, y, melhores=1)[0][:3])
    return min(r)


def rastrear(T, C, x, y, passo=3, fps_clipe=30., melhores=8, lado=190):
    """Candidatos por quadro e o caminho mais coerente no tempo. (x, y): onde o campeão está no primeiro quadro (None = procurar).
    -> lista de (quadro do vídeo, custo, x, y, rumo, clipe, fase). Em T.jan ficam as janelas de TODOS os quadros: o resto não precisa ler o vídeo de novo."""
    K, Q, v, perdido = [], [], np.zeros(2), 0
    p, T.jan = None if x is None else np.array([x, y], float), {}
    for q, I in T.quadros():
        if p is None:
            p = np.array(achar(T, C, I)[1:])
        u_, v_, _ = C.cam.tela(np.array([*(p + v * ((q - T.q0) % passo) / passo), 1.]))
        o = [int(np.clip(z / T.k - lado // 2, 0, m - lado)) for z, m in ((u_, I.shape[1]), (v_, I.shape[0]))]
        T.jan[q] = (I[o[1]:o[1] + lado, o[0]:o[0] + lado].copy(), *o)
        if (q - T.q0) % passo:
            continue
        c = C.grosso(T, I, *(p + v), melhores=melhores)
        perdido = 0 if c[0][0] < ACHOU else perdido + 1
        if perdido >= 5 and perdido % 5 == 0:                                     # habilidade, corte ou saiu da tela: procura de novo
            a = achar(T, C, I)
            if a[0] < min(ACHOU, c[0][0]):
                p, v, perdido = np.array(a[1:]), np.zeros(2), 0
                c = C.grosso(T, I, *p, melhores=melhores)
        n = np.array(c[0][1:3])
        v = np.clip(.6 * v + .4 * (n - p), -.35, .35)
        p = n
        K.append(c)
        Q.append(q)
    dt = passo / T.fps
    M, volta = [np.array([k[0] for k in K[0]])], []
    for a, b in zip(K[:-1], K[1:]):
        W = np.zeros((len(a), len(b)))
        for i, s in enumerate(a):
            for j, t in enumerate(b):
                w = .15 * min(np.hypot(t[1] - s[1], t[2] - s[2]) / .3, 3) ** 2 + .10 * min(abs(dif(t[3], s[3])) / 40, 2)
                if s[4] != t[4]:
                    w += .12
                else:
                    d = C.poses[s[4]][1]
                    e = (t[5] - s[5] - dt * fps_clipe + d / 2) % d - d / 2
                    w += .10 * min(abs(e) / 4, 2)
                W[i, j] = M[-1][i] + w + t[0]
        volta.append(W.argmin(0))
        M.append(W.min(0))
    j = int(M[-1].argmin())
    r = [j]
    for v_ in volta[::-1]:
        j = int(v_[j])
        r.append(j)
    return [(q, *k[i]) for q, k, i in zip(Q, K, r[::-1])]

# vídeo -> (campeão, skin, distância da câmera em m, f em px, centro, clipes que podem aparecer)
VIDEOS = {
    'xB-yOHyLR7I': dict(ch='zed', sk=58, D=14.5, clipes=('RAW_Run', 'Run_Fast', 'Run_Haste', 'RAW_Run_Leadin', 'RAW_Idle1')),
    '4VpFzQRYSAM': dict(ch='lux', sk=72, D=14.6, clipes=('Run_Normal', 'Idle1')),
    'wwJ2Ar_CxUQ': dict(ch='ashe', sk=52, D=14.5, clipes=('Run', 'Run2', 'Run3', 'Idle1')),
    'j-sEa9sM4Hg': dict(ch='garen', sk=11, D=14.5, clipes=('Run_Base', 'Run_Fast', 'Run_Haste', 'Idle1_Base', 'Idle_Enter_BASE')),
    '52pQd4imSWM': dict(ch='hecarim', sk=7, D=14.5, clipes=('Run', 'Run2', 'Run3', '56f6d84b')),
    '2PhB88_2370': dict(ch='drmundo', sk=2, D=14.5, clipes=('50d288ad', 'Run_-90', 'Run_90', '144760fe', 'Idle_In')),
    '0086_Q1': dict(ch='garen', sk=0, D=17.1, clipes=('Run_Spell1', 'Run_Fast', 'Run_Base', 'Idle1_Base')),
}


def montar(video, t0, t1, fases=3., bg=None):
    """-> (Trecho, Casador) de um vídeo da tabela. fases: um gabarito a cada tantos quadros do clipe; bg: (t0, t1) de onde sai o fundo."""
    c = VIDEOS[video.split('@')[-1]]                                                # sintético: 'nome@origem'
    b = Boneco(c['ch'], c['sk'], sem=c.get('sem', ()))
    arq = PASTA / 'fontes' / f'{video}.mp4'
    import cv2
    v = cv2.VideoCapture(str(arq))
    larg, alto = int(v.get(3)), int(v.get(4))
    v.release()
    k = 2 if alto > 800 else 1
    T = Trecho(arq, *(bg or (t0, t1)), k=k)
    T.q0, T.q1 = int(round(t0 * T.fps)), int(round(t1 * T.fps))
    poses = {n: ((lambda q, n=n: b.quadro(n, q, 2)), max(1, len(b.clipe(n)[0]) - 1)) for n in c['clipes']}
    f = {n: max(2, int(d / ((fases if d < 100 else 2 * fases) if 'dle' not in n and n != '56f6d84b' and n != '144760fe' else 15))) for n, (_, d) in poses.items()}
    C = Casador(Camera(c.get('f', 1484 if alto > 800 else 989), larg / 2, alto / 2, c['D']), b, poses, fases=f, passo_g=6 if alto > 800 else 5)
    C.ganho = np.array(c.get('ganho', [[1, 1, 1], [0, 0, 0]]), 'f4')
    return T, C


def _jpg(im):
    import cv2
    return cv2.imencode('.jpg', im[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 98])[1].tobytes()


def _abre(j):
    import cv2
    return (cv2.imdecode(np.frombuffer(j[0], 'u1'), 1)[..., ::-1], *j[1:]) if isinstance(j[0], bytes) else j


def seguir(video, t0, t1, passo=2, bg=None, x=None, y=None, folha_=True):
    """Rastreia um trecho e grava caminho e janelas em PASTA/trilhas (retoma se já existe)."""
    import pickle
    g = PASTA / 'trilhas' / f'{video}_{t0:g}_{t1:g}.pkl'
    if g.exists():
        return pickle.loads(g.read_bytes())
    T, C = montar(video, t0, t1, bg=bg)
    r = rastrear(T, C, x, y, passo)
    bons = np.array([l[0] for l in r if l[1] < ACHOU] or [-99])
    d = dict(video=video, t0=t0, t1=t1, bg=bg, fps=T.fps, linha=r, jan={q: (_jpg(j[0]), *j[1:]) for q, j in T.jan.items() if np.abs(bons - q).min() <= 12})
    g.parent.mkdir(exist_ok=True)
    g.write_bytes(pickle.dumps(d))
    g.with_suffix('.grossa.json').write_text(json.dumps(dict(linha=r, fps=T.fps, t0=t0, t1=t1, res=f'{T.larg}x{T.alto}'), default=float))
    if folha_:
        mostrar(T, C, r[::max(1, len(r) // 60)], g.with_suffix('.jpg'), cols=12, zoom=1)
    return d


def mostrar(T, C, linha, saida, cols=10, zoom=2, L=80):
    """Folha: em cima o vídeo, embaixo o boneco por cima dele, na pose achada."""
    from PIL import Image
    quer = {l[0]: l for l in linha}
    cel = []
    for q, I in (T.jan.items() if hasattr(T, 'jan') else T.quadros()):
        if q in quer:
            _, c, x, y, g, n, f = quer[q]
            u, v, _ = C.cam.tela(np.array([x, y, 1.]))
            i, m, cx = recorte(T, I, u, v, L, 3)
            d, a = desenhar(C.cam, C.b, no_chao(C.poses[n][0](f), x, y, g), cx, C.ganho)
            cel.append(np.vstack([i, d * a[..., None] + i * (1 - a[..., None])]))
        if len(cel) == len(quer):
            break
    while len(cel) % cols:
        cel.append(np.zeros_like(cel[0]))
    im = np.vstack([np.hstack(cel[k:k + cols]) for k in range(0, len(cel), cols)]).clip(0, 255).astype('u1')
    Image.fromarray(im).resize((im.shape[1] * zoom, im.shape[0] * zoom), Image.LANCZOS).save(saida, quality=88)


def _de_pickle(video, t0, t1):
    import pickle
    return pickle.loads((PASTA / 'trilhas' / f'{video}_{t0:g}_{t1:g}.pkl').read_bytes())


def aberto(d):
    """(Trecho, Casador) de um trecho já rastreado, lendo só as janelas guardadas."""
    T, C = montar(d['video'], d['t0'], d['t1'], bg=d['bg'])
    T.jan = {q: _abre(j) for q, j in d['jan'].items()}
    bons = sorted((l for l in d['linha'] if l[0] in T.jan), key=lambda l: l[1])[:12]
    if bons and 'ganho' not in VIDEOS[d['video'].split('@')[-1]]:
        C.aprender_cor(T, [(T.jan[l[0]], *l[2:]) for l in bons])
    return T, C


def _meio(g):
    """Média circular robusta (graus) e quanto 3/4 dos valores se afastam dela."""
    m = np.angle(np.exp(1j * np.radians(g)).mean(), deg=True)
    m += np.median(dif(g, m))
    return m, np.percentile(np.abs(dif(g, m)), 75)


def eventos(linha, minimo=18, fps=60):
    """Mudanças de rumo na busca grossa: patamares do rumo do corpo antes e depois, com o corpo olhando para onde anda.
    -> [(quadro, graus, 'parado' | 'corre')] (como estava antes da virada)"""
    q, c, x, y, g = (np.array([l[k] for l in linha], float) for k in range(5))
    X, ev = np.c_[x, y], []
    ok = c < min(np.percentile(c, 10) + .28, 1.05)

    def lado(a):
        t = q[a] / fps
        M = np.c_[np.ones(len(t)), t - t.mean()]
        s = np.linalg.lstsq(M, X[a], rcond=None)[0]
        return np.hypot(*s[1]), rumo_do_caminho(*s[1]), np.sqrt(np.mean((M @ s - X[a]) ** 2))
    u, m = fps / 60, 5 if fps > 40 else 3
    for i in range(len(q)):
        a, b = (q >= q[i] - 20 * u) & (q <= q[i] - 5 * u), (q >= q[i] + 7 * u) & (q <= q[i] + 22 * u)
        if a.sum() < m or b.sum() < m or (a & ok).sum() < .7 * a.sum() or (b & ok).sum() < .7 * b.sum():
            continue
        a, b = a & ok, b & ok
        (ga, ea), (gb, eb) = _meio(g[a]), _meio(g[b])
        d = float(dif(gb, ga))
        (va, ra, xa), (vb, rb, xb) = lado(a), lado(b)
        if max(ea, eb) > 16 or abs(d) < minimo or vb < 2.2 or abs(dif(rb, gb)) > 30 or xb > .12:
            continue
        if va >= 1 and (va < 2.2 or abs(dif(ra, ga)) > 30 or xa > .12):
            continue
        ev.append((int(q[i]), d, 'parado' if va < 1 else 'corre', ea + eb + 100 * (xa + xb)))
    s = []
    while ev:
        k = min(ev, key=lambda e: e[3] - .3 * abs(e[1]))
        s.append(k[:3])
        ev = [e for e in ev if abs(e[0] - k[0]) > 16 * u]
    return sorted(s)


def refinar(d, voltas=60, so=None):
    """Ajuste fino nos quadros com janela e casamento aceito. so: [(q0, q1)], faixas de quadros (None = todos).
    -> [[quadro, custo, x, y, rumo, clipe, fase]] (grava em trilhas/*.fino.json)"""
    g = PASTA / 'trilhas' / f"{d['video']}_{d['t0']:g}_{d['t1']:g}.fino.json"
    velho = json.loads(g.read_text()) if g.exists() else []
    if velho and so is None:
        return velho
    tem = {l[0] for l in velho}
    so = [(a, b) for a, b in so if not all(q in tem for q in range(int(a) + 4, int(b) - 4) if q in d['jan'])] if so is not None else None
    if so == []:
        return velho
    T, C = aberto(d)
    L = {l[0]: l for l in d['linha'] if l[1] < ACHOU * 1.15}
    qs, r, ant = np.array(sorted(L)), [], None
    for q in sorted(T.jan):
        if not len(qs) or np.abs(qs - q).min() > 2 or so is not None and not any(a <= q <= b for a, b in so):
            ant = None
            continue
        ini = [L[int(qs[np.abs(qs - q).argmin()])][2:]]
        if ant is not None and ant[0] == q - 1 and ant[1] < ACHOU:
            tick = C.b.clipe(ant[5])[3] / T.fps
            w = 2 * np.array(ant[2:4]) - np.array(r[-2][2:4]) if len(r) > 1 and r[-2][0] == q - 2 else np.array(ant[2:4])
            ini.insert(0, (*w, ant[4], ant[5], ant[6] + tick))
        m = []
        for x, y, g_, n, f in ini:
            c, x, y, g_, f = C.fino(T, T.jan[q], x, y, g_, n, f, voltas=voltas)
            m.append((c, x, y, g_ % 360, n, f))
            if c < .55 * ACHOU:
                break
        ant = [int(q), *min(m, key=lambda z: z[0])]
        r.append(ant)
    novo = {l[0] for l in r}
    r = sorted([[round(z, 4) if isinstance(z, float) else z for z in l] for l in r] + [l for l in velho if l[0] not in novo])
    g.write_text(json.dumps(r))
    return r


# ------------------------------------------------------------------------------------------------------------------ do caminho às medidas
def bons(r, folga=.22):
    """Quadros confiáveis: custo até `folga` acima do décimo melhor do trecho (o piso muda de skin para skin)."""
    c = np.array([l[1] for l in r])
    return c < min(np.percentile(c, 10) + folga, ACHOU)


def rumo_do_caminho(X, Y):
    """Rumo do boneco (frente = -y girada) que olha na direção do deslocamento."""
    return np.degrees(np.arctan2(X, -Y))


def quinas(r, fps, meia=.30, minimo=12., vel_min=1.2):
    """Mudanças de direção num trecho refinado. Só usa a POSIÇÃO: duas retas de velocidade constante, antes e depois, que se encontram no instante t0; o rumo do corpo não entra.
    -> [dict(q0 = quadro fracionário da quina, antes, depois = rumo do caminho, v1, v2 em m/s, erro em m)]"""
    ok = bons(r)
    q, x, y = (np.array([l[k] for l in r], float) for k in (0, 2, 3))
    n, achou = int(meia * fps), []
    cada = float(np.median(np.diff(q)))
    for c in np.arange(q[0] + n, q[-1] - n + 1):
        i = ok & (np.abs(q - c) <= n)
        a, b = i & (q <= c), i & (q >= c)
        if a.sum() < .6 * n / cada or b.sum() < .6 * n / cada:
            continue
        # x(t) = x0 + v1 min(t,0) + v2 max(t,0)
        t = (q[i] - c) / fps
        M = np.c_[np.ones(len(t)), np.minimum(t, 0), np.maximum(t, 0)]
        s, _, _, _ = np.linalg.lstsq(M, np.c_[x[i], y[i]], rcond=None)
        e = np.sqrt(np.mean((M @ s - np.c_[x[i], y[i]]) ** 2))
        achou.append((c, e, *s[1], *s[2]))
    r_ = []
    if not achou:
        return r_
    A = np.array(achou)
    v1, v2 = np.hypot(A[:, 2], A[:, 3]), np.hypot(A[:, 4], A[:, 5])
    g1, g2 = rumo_do_caminho(A[:, 2], A[:, 3]), rumo_do_caminho(A[:, 4], A[:, 5])
    forca = np.where((v1 > vel_min) & (v2 > vel_min), np.abs(dif(g2, g1)), 0)
    livre = np.ones(len(A), bool)
    while True:
        k = np.flatnonzero(livre & (forca > minimo) & (A[:, 1] < .05))
        if not len(k):
            break
        k = k[(A[k, 1] - .0004 * forca[k]).argmin()]
        r_.append(dict(q0=float(A[k, 0]), antes=float(g1[k]), depois=float(g2[k]), v1=float(v1[k]), v2=float(v2[k]), erro=float(A[k, 1])))
        livre &= np.abs(A[:, 0] - A[k, 0]) > n * .7
    return sorted(r_, key=lambda z: z['q0'])


def giro(r, fps, k, antes=.25, depois=.6):
    """Curva do rumo do corpo em volta da quina k. -> dict com tempos (ms, contados da quina) em que o corpo cumpriu 10, 50 e 90 % do giro, velocidade máxima e a curva."""
    ok = bons(r, .36)                                                            # durante o giro o clipe pode não ser o certo: aceita custo um pouco maior
    q, g = np.array([l[0] for l in r], float), np.array([l[4] for l in r])
    i = ok & (q >= k['q0'] - antes * fps) & (q <= k['q0'] + depois * fps)
    if i.sum() < 8:
        return None
    t = (q[i] - k['q0']) / fps
    d = dif(k['depois'], k['antes'])
    u = np.unwrap(np.radians(g[i]))
    u = np.degrees(u - u[np.abs(t + .1).argmin()])
    ini = np.median(u[t < -.03]) if (t < -.03).sum() > 2 else None
    fim = np.median(u[(t > .3)]) if (t > .3).sum() > 2 else None
    if ini is None or fim is None:
        return None
    A = fim - ini
    if abs(dif(A, d)) > max(25, .35 * abs(d)):
        return None
    f = (u - ini) / A
    f = np.array([np.median(f[max(0, j - 1):j + 2]) for j in range(len(f))])

    c = np.flatnonzero((f[1:] >= .5) & (f[:-1] < .5) & (t[1:] > -.12))             # o meio do giro; 10 % é a última passagem antes dele, 90 % a primeira depois
    if not len(c):
        return None

    def passa(z):
        j = np.flatnonzero((f[1:] >= z) & (f[:-1] < z))
        j = j[j <= c[0]][-1:] if z < .5 else j[j >= c[0]][:1]
        return float(np.interp(z, f[j[0]:j[0] + 2], t[j[0]:j[0] + 2]) * 1000) if len(j) and t[j[0] + 1] - t[j[0]] < 3.5 / fps else None      # buraco de mais de 3 quadros: não sei
    return dict(graus=float(A), caminho=float(d), t10=passa(.1), t50=passa(.5), t90=passa(.9), curva=[(round(float(a) * 1000), round(float(b), 3)) for a, b in zip(t, f)])


def formas(curva, graus, ate=420):
    """Que lei descreve a curva do giro? Ajusta (início, tempo) de cada forma por erro absoluto (aguenta um quadro ruim).
    -> {forma: (erro médio em graus, início em ms, tempo em ms, velocidade máxima em graus/s ou None)}: 'reta' e 'suave' = duração; 'exp' = constante de tempo; 'teto' = exp com velocidade máxima."""
    from scipy.optimize import minimize
    t, f = np.array([c for c in curva if -150 <= c[0] <= ate], float).T
    A = abs(graus)
    r = {}

    def teto(x, T, w):
        """vel = min(w, falta / T): velocidade constante até faltar w T, exponencial depois"""
        x, s = np.maximum(x, 0) / 1000, T / 1000
        q = max(A - w * s, 0)
        x1 = q / w
        return np.where(x < x1, w * x, A - (A - q) * np.exp(-np.maximum(x - x1, 0) / s)) / A
    F = dict(reta=lambda x, T: np.clip(x / T, 0, 1), suave=lambda x, T: (lambda u: u * u * (3 - 2 * u))(np.clip(x / T, 0, 1)), exp=lambda x, T: 1 - np.exp(-np.maximum(x, 0) / T), teto=teto)
    for n, g in F.items():
        def J(p):
            if p[1] < 3 or n == 'teto' and p[2] < 100:
                return 9e9
            return np.abs(g(t - p[0], *p[1:]) - f).mean() * A
        ini = [(a, T) for a in (-40, 0, 40) for T in ((25, 50, 90) if n in ('exp', 'teto') else (30, 90, 180, 330))]
        ini = [(*z, w) for z in ini for w in (900, 2000)] if n == 'teto' else ini
        m = min((minimize(J, z, method='Nelder-Mead', options=dict(maxfev=400)) for z in ini), key=lambda o: o.fun)
        r[n] = (round(float(m.fun), 2), *(round(float(x), 1) for x in m.x), *([] if n == 'teto' else [None]))
    return r


def cadencia(r, fps, boneco, minimo=16):
    """Trechos em que o mesmo clipe corre com fase contínua -> [dict(clipe, q0, q1, vel m/s, ritmo = quadros do clipe por segundo de vídeo, nativo = o do arquivo, razao, erro em quadros)]"""
    s, ok = [], bons(r, .3)
    L = [l for l, k in zip(r, ok) if k and l[5] in boneco.arq]
    i = 0
    while i < len(L):
        n, N = L[i][5], max(1, len(boneco.clipe(L[i][5])[0]) - 1)
        nat = boneco.clipe(n)[3]
        j, f = i + 1, [L[i][6]]
        while j < len(L) and L[j][5] == n and L[j][0] - L[j - 1][0] <= 4:
            dt = (L[j][0] - L[j - 1][0]) / fps
            d = (L[j][6] - f[-1] - dt * nat + N / 2) % N - N / 2 + dt * nat          # passo de fase mais próximo do nativo
            if abs(d - dt * nat) > .12 * N + 1:
                break
            f.append(f[-1] + d)
            j += 1
        q = np.array([l[0] for l in L[i:j]], float)
        if len(q) > 5 and q[-1] - q[0] >= minimo:
            t, f, w = q / fps - q[0] / fps, np.array(f), np.ones(len(q))
            for _ in range(6):
                c = np.polyfit(t, f, 1, w=w)
                w = 1 / np.sqrt(1 + ((np.polyval(c, t) - f) / .5) ** 2)
            v = np.hypot(*np.polyfit(t, np.array([l[2:4] for l in L[i:j]]), 1)[0])
            s.append(dict(clipe=n, q0=int(q[0]), q1=int(q[-1]), vel=round(float(v), 2), ritmo=round(float(c[0]), 1), nativo=round(float(nat), 1), razao=round(float(c[0] / nat), 3), erro=round(float(np.abs(np.polyval(c, t) - f).mean()), 2), fase0=round(float(np.polyval(c, 0) % N), 1)))
        i = max(j, i + 1)
    return s


def degraus(r, fps, q0, q1, maximo=4, tau=None):
    """O rumo do corpo entre os quadros q0 e q1 como resposta a ordens sucessivas: cada ordem k muda o alvo de A_k graus no instante t_k e o corpo fecha a falta com a MESMA constante de tempo.
    -> dict(tau ms, passos [(quadro, graus)], erro em graus, n) ou None. O número de ordens é o menor que não melhora mais de 30 % (nem 0,4 grau) com mais uma."""
    from scipy.optimize import minimize
    L = [l for l, ok in zip(r, bons(r, .36)) if ok and q0 <= l[0] <= q1]
    if len(L) < 12:
        return None
    t = np.array([l[0] for l in L], float) / fps * 1000
    g = np.degrees(np.unwrap(np.radians([l[4] for l in L])))
    g = np.array([np.median(g[max(0, j - 1):j + 2]) if abs(g[j] - np.median(g[max(0, j - 1):j + 2])) > 12 else g[j] for j in range(len(g))])

    def modelo(ts, T):
        M = np.array([np.where(t > a, 1 - np.exp(-np.maximum(t - a, 0) / T), 0) for a in ts]).T
        M = np.c_[np.ones(len(t)), M]
        w = np.ones(len(t))
        for _ in range(4):                                                         # mínimos quadrados robustos nas amplitudes
            s = np.linalg.lstsq(M * w[:, None], g * w, rcond=None)[0]
            w = 1 / np.sqrt(1 + ((M @ s - g) / 2) ** 2)
        return s, np.abs(M @ s - g).mean()

    def J(p):
        T = tau or p[-1]
        ts = p if tau else p[:-1]
        if not 6 < T < 110 or min(ts) < t[0] or max(ts) > t[-1] - 40 or len(ts) > 1 and np.diff(np.sort(ts)).min() < 25:
            return 9e9
        return modelo(ts, T)[1]
    melhor, ts = None, []
    for n in range(1, maximo + 1):
        op = []
        for a in np.arange(t[0] + 20, t[-1] - 60, 33):
            if all(abs(a - b) > 30 for b in ts):
                op.append((J(np.array([*ts, a] + ([] if tau else [45.]))), a))
        if not op:
            break
        cand = []
        for _, a in sorted(op)[:3]:
            z = np.array([*ts, a] + ([] if tau else [melhor[2] if melhor else 45.]))
            cand.append(minimize(J, z, method='Nelder-Mead', options=dict(maxfev=500, initial_simplex=np.vstack([z, z + np.eye(len(z)) * 14]))))
        m = min(cand, key=lambda o: o.fun)
        if melhor and (m.fun > .7 * melhor[0] or m.fun > melhor[0] - .4):
            break
        ts, T = list(m.x if tau else m.x[:-1]), tau or float(m.x[-1])
        melhor = (float(m.fun), ts, T)
    e, ts, T = melhor
    A = modelo(ts, T)[0][1:]
    return dict(tau=round(T, 1), passos=[(round(float(a) / 1000 * fps, 2), round(float(b), 1)) for a, b in sorted(zip(ts, A))], erro=round(e, 2), n=len(t))


def adiantamento(T, C, r, q0, graus, antes=5, depois=11, grade=(-60, -40, -20, 0, 20, 40, 60, 80), tau=43.):
    """Quantos ms o tronco chega antes do quadril numa virada de `graus` que começa perto do quadro q0, e quantos a cabeça chega antes do tronco.
    Hipótese: quadril, tronco e cabeça fazem a mesma curva exponencial, deslocada no tempo. O custo é somado em todos os quadros, com início e constante de tempo livres.
    -> dict(tronco ms, cabeca ms, tau, inicio, custos {ms: custo médio}, meia = largura em que o custo sobe 2 % (ms))"""
    from scipy.optimize import minimize
    nomes = [n.lower() for n in C.b.E.nomes]
    it, ic = nomes.index('spine1' if 'spine1' in nomes else 'spine'), nomes.index('head')
    ms, ok = 1000 / T.fps, bons(r, .4)
    A = [l for l, k in zip(r, ok) if k and q0 - 16 <= l[0] <= q0 - 2]
    F = [l for l in r if q0 - antes <= l[0] <= q0 + depois and l[0] in T.jan]
    if len(A) < 4 or len(F) < 10:
        return None
    g0, D = _meio(np.array([l[4] for l in A]))[0], []
    # nada do ajuste rígido dos quadros do giro entra aqui: ele já teria engolido a torção. Fase: reta pelos quadros limpos de fora; lugar: a reta de antes até a quina, a de depois em diante
    B = [l for l, k in zip(r, bons(r, .3)) if k and (q0 - 24 <= l[0] <= q0 - 2 or q0 + 10 <= l[0] <= q0 + 32)]
    n = max({l[5] for l in B}, key=lambda n: sum(l[5] == n for l in B))
    N, nat = max(1, len(C.b.clipe(n)[0]) - 1), C.b.clipe(n)[3] / T.fps
    P = np.array([(l[0] - q0, l[6]) for l in B if l[5] == n])
    cad, f0 = min(((np.abs((P[:, 1] - k * nat * P[:, 0] - f + N / 2) % N - N / 2).mean(), k * nat, f) for k in np.arange(.8, 1.5, .02) for f in np.arange(0, N, .5)))[1:]
    a_, d_ = (np.array([(l[0] - q0, l[2], l[3]) for l in B if (l[0] < q0) == c]) for c in (True, False))
    if len(a_) < 5 or len(d_) < 5:
        return None
    ra, rd = np.polyfit(a_[:, 0], a_[:, 1:], 1), np.polyfit(d_[:, 0], d_[:, 1:], 1)
    dv, dp = ra[0] - rd[0], ra[1] - rd[1]
    tc = float(np.clip(-(dv @ dp) / (dv @ dv), -6, 8))                             # instante em que as duas retas mais se aproximam
    lug = {}
    for l in F:
        t = l[0] - q0
        lug[l[0]] = (ra if t < tc else rd)[0] * t + (ra if t < tc else rd)[1]
        u, v, _ = C.cam.tela(np.array([*lug[l[0]], 1.]))
        D.append((l, C.b.local(n, (f0 + cad * t) % N), *recorte(T, T.jan[l[0]], u, v, 100, 3)))
    h = lambda t, T_: graus * (1 - np.exp(-max(t, 0) / T_))

    def J(p, L, Lc, lugar=None):
        t0, T_ = p[0] * ms, p[1] * 10
        if not 8 < T_ < 120:
            return 9.
        c = 0.
        lugar = lugar or lug
        for l, loc, i, m, cx in D:
            t = (l[0] - q0) * ms - t0
            a = h(t, T_)
            b_ = h(t + L, T_)
            V = C.b.malha(loc, giro=((it, b_ - a), (ic, h(t + L + Lc, T_) - b_)))
            c += min(C.avaliar(i, m, cx, V, *lugar[l[0]], g0 + a), 1.2)
        return c / len(D)

    def ajeita(p, L):
        """lugar de cada quadro para estas curvas (poucos cm)"""
        t0, T_, s = p[0] * ms, p[1] * 10, {}
        for l, loc, i, m, cx in D:
            t = (l[0] - q0) * ms - t0
            a = h(t, T_)
            V = C.b.malha(loc, giro=((it, h(t + L, T_) - a),))
            f = lambda k: C.avaliar(i, m, cx, V, *(lug[l[0]] + k * .05), g0 + a) + 2e-3 * (k @ k)
            s[l[0]] = lug[l[0]] + .05 * minimize(f, np.zeros(2), method='Nelder-Mead', options=dict(maxfev=14, initial_simplex=np.array([[0, 0], [1, 0], [0, 1.]]))).x
        return s
    acha = lambda L, Lc, z, n: minimize(J, z, args=(L, Lc), method='Nelder-Mead', options=dict(maxfev=n, initial_simplex=np.array([z, z + [1, 0], z + [0, 1.5]])))
    z, cs = np.array([0., tau / 10]), {}
    for L in sorted(grade, key=abs):
        o = acha(L, 0, z + [L / 2 / ms, 0], 14)
        lu = ajeita(o.x, L)
        o = minimize(J, o.x, args=(L, 0, lu), method='Nelder-Mead', options=dict(maxfev=10, initial_simplex=np.array([o.x, o.x + [.6, 0], o.x + [0, .8]])))
        cs[L] = (float(o.fun), o.x, lu)
    L = min(cs, key=lambda k: cs[k][0])

    def vertice(cs, L):
        k = sorted(cs)
        i = k.index(L)
        if not 0 < i < len(k) - 1:
            return float(L), None
        y = [cs[k[i + d]][0] for d in (-1, 0, 1)]
        e = y[0] - 2 * y[1] + y[2]
        x = .5 * (y[0] - y[2]) / e if e > 0 else 0.
        return float(L + x * (k[i + 1] - k[i])), float((2 * .02 * y[1] / e) ** .5 * (k[i + 1] - k[i])) if e > 0 else None
    Lt, meia = vertice(cs, L)
    cc = {}
    for Lc in (-40, -20, 0, 20, 40):
        cc[Lc] = (J(cs[L][1], L, Lc, cs[L][2]),)
    Lc, mc = vertice(cc, min(cc, key=lambda k: cc[k][0]))
    return dict(tronco=round(Lt), meia=meia and round(meia), cabeca=round(Lc), meia_cabeca=mc and round(mc), tau=round(float(cs[L][1][1] * 10), 1), inicio=round(float(q0 + cs[L][1][0]), 2),
                custos={k: round(v[0], 3) for k, v in sorted(cs.items())}, custos_cabeca={k: round(v[0], 3) for k, v in sorted(cc.items())})


def pesos(T, C, r, q0, q1, de, para, fase_de, fase_para, w=np.linspace(0, 1, 9), voltas=24):
    """Peso da mistura quadro a quadro entre dois clipes: para cada peso, a pose é o slerp local e só lugar e rumo são ajustados.
    de, para: nomes dos clipes; fase_de, fase_para: funções quadro do vídeo -> fase. -> [(quadro, peso melhor, custo, [custo por peso])]"""
    from scipy.optimize import minimize
    L = [l for l, ok in zip(r, bons(r, .2)) if ok]                                 # lugar e rumo de partida: interpolados só entre quadros bons
    Q, X = np.array([l[0] for l in L], float), np.array([l[2:5] for l in L], float)
    X[:, 2] = np.degrees(np.unwrap(np.radians(X[:, 2])))
    s, ant, e = [], None, np.array([.06, .06, 6.])
    para_de = lambda n: 'nter' not in n and n != 'Idle_In'                          # clipe de entrada não dá a volta
    for q in range(int(q0), int(q1) + 1):
        if q not in T.jan:
            continue
        p0 = np.array([np.interp(q, Q, X[:, k]) for k in range(3)])
        a, b = C.b.local(de, fase_de(q), para_de(de)), C.b.local(para, max(0, fase_para(q)), para_de(para))
        u, v, _ = C.cam.tela(np.array([p0[0], p0[1], 1.]))
        i, m, cx = recorte(T, T.jan[q], u, v, 100, 3)
        cs, onde = [], []
        for z in w:
            V = C.b.malha((a[0] * (1 - z) + b[0] * z, slerp(a[1], b[1], z), a[2] * (1 - z) + b[2] * z))
            f = lambda k: C.avaliar(i, m, cx, V, *(p0 + k * e))
            ini = min([np.zeros(3)] + [(o - p0) / e for o in ([ant] if ant is not None else []) + onde[-1:]], key=f)
            o = minimize(f, ini, method='Nelder-Mead', options=dict(maxfev=voltas, initial_simplex=np.vstack([ini, ini + np.eye(3)])))
            cs.append(float(o.fun))
            onde.append(p0 + o.x * e)
        k = int(np.argmin(cs))
        ant, x = onde[k], float(w[k])
        if 0 < k < len(w) - 1:                                                    # vértice da parábola pelos três pontos
            d = cs[k - 1] - 2 * cs[k] + cs[k + 1]
            x += (w[1] - w[0]) * .5 * (cs[k - 1] - cs[k + 1]) / d if d > 0 else 0
        s.append((q, round(x, 3), round(cs[k], 4), [round(c, 4) for c in cs]))
    return s


def mistura(T, C, r, q0, de=None, para=None, antes=4, depois=18):
    """Mistura entre dois clipes (parado -> corrida, corrida -> parado) em volta do quadro q0: descobre os dois clipes e as fases nos lados limpos, prolonga as fases e mede o peso quadro a quadro.
    -> dict(de, para, pesos [(quadro, peso, custo)])"""
    fps, B = T.fps, [l for l, k in zip(r, bons(r, .4)) if k]

    def reta(a, b, quer):
        L = [l for l in B if a <= l[0] <= b]
        if not L:
            return None
        n = quer or max({l[5] for l in L}, key=lambda n: sum(l[5] == n for l in L))
        N, nat = max(1, len(C.b.clipe(n)[0]) - 1), C.b.clipe(n)[3] / fps
        # fase no quadro q0 e cadência (a corrida acelera com a velocidade): as que melhor explicam até 6 quadros limpos juntos
        fs, D = np.arange(0, N, max(.5, N / 60)), []
        for l in L[::max(1, len(L) // 6)][:6]:
            u, v, _ = C.cam.tela(np.array([l[2], l[3], 1.]))
            D.append((l, *recorte(T, T.jan[l[0]], u, v, 100, 3)))
        soma = lambda f, k: sum(C.avaliar(i, m, cx, C.poses[n][0](f + (l[0] - q0) * nat * k), *l[2:5]) for l, i, m, cx in D)
        ks = (1.,) if 'dle' in n or n in ('56f6d84b', '144760fe') else (.9, 1., 1.1, 1.2, 1.3, 1.4)
        _, f0, k = min((soma(f, k), f, k) for k in ks for f in fs)
        if len(ks) > 1:
            _, f0, k = min((soma(f, z), f, z) for z in np.arange(k - .06, k + .061, .03) for f in f0 + np.arange(-1, 1.1, .5))
        nat = nat * k
        return n, (lambda q: (f0 + (q - q0) * nat) % N), len(L)
    a, b = reta(q0 - 24, q0 - 3, de), reta(q0 + 12, q0 + 34, para)
    if not a or not b:
        return None
    p = pesos(T, C, r, q0 - antes, q0 + depois, a[0], b[0], a[1], b[1])
    return dict(de=a[0], para=b[0], fase_de=float(a[1](q0)), fase_para=float(b[1](q0)), n=(a[2], b[2]), pesos=[x[:3] for x in p])


# ------------------------------------------------------------------------------------------------------------------ prova do medidor
def curva_do_giro(t, tipo, ms):
    """Fração 0..1 do giro no tempo t (s) depois da ordem. tipo: 'reta' (velocidade constante, dura `ms`), 'exp' (aproxima com constante de tempo `ms`), 'estalo'."""
    t = np.maximum(t, 0)
    return (t > 0) * 1. if tipo == 'estalo' or ms <= 0 else np.clip(t * 1000 / ms, 0, 1) if tipo == 'reta' else 1 - np.exp(-t * 1000 / ms)


def sintetico(origem, nome, eventos, vel=3.45, x=-3.5, y=.5, rumo=90., corre=None, para=None, cad=1., mistura=100., tipo_mistura='reta', bg=None, crf=23, semente=1):
    """Vídeo falso com verdade conhecida: o boneco do vídeo `origem` corre sobre o fundo dele, com sombra, compressão H.264 e ruído.
    eventos: [(segundos, 'vira', graus, tipo, ms[, ms que o tronco chega antes do quadril]) | (segundos, 'anda') | (segundos, 'para') | (segundos, 'fim')]. Rumo do deslocamento e do corpo são o mesmo eixo: frente = -y girado de `rumo`.
    -> lista por quadro (quadro, x, y, rumo do corpo, rumo do caminho, peso da corrida, fase); grava fontes/NOME@ORIGEM.mp4."""
    import subprocess
    (PASTA / 'trilhas').mkdir(parents=True, exist_ok=True)
    c, nome = VIDEOS[origem], f'{nome}@{origem}'
    b = Boneco(c['ch'], c['sk'])
    corre, para = corre or c['clipes'][0], para or c['clipes'][-1]
    T, C = montar(origem, *bg, bg=bg)
    fps, H, W = 60, T.fundo.shape[0] * T.k // 2 * 2, T.fundo.shape[1] * T.k // 2 * 2
    import cv2
    chao = cv2.resize(T.fundo, (W, H), interpolation=cv2.INTER_CUBIC).clip(0, 255)
    g = np.random.default_rng(semente)
    arq = PASTA / 'fontes' / f'{nome}.mp4'
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-threads', '2',
                          '-crf', str(crf), '-pix_fmt', 'yuv420p', str(arq)], stdin=subprocess.PIPE)
    ev, V, giros = sorted(eventos, key=lambda e: e[0]), [], []
    anda, t_m, w0, w, fase, fase_i, cam_r = False, -9., 0., 0., 0., 0., rumo
    fr, fi = b.clipe(corre)[3], b.clipe(para)[3]
    for q in range(int(ev[-1][0] * fps)):
        t = q / fps
        while ev and ev[0][0] <= t + 1e-9:
            e = ev.pop(0)
            if e[1] == 'vira':
                giros.append((e[0], e[5] if len(e) > 5 else 0, e[2], e[3], e[4]))
                cam_r += e[2]
            elif e[1] in ('anda', 'para'):
                anda, t_m, w0 = e[1] == 'anda', e[0], w
                fase = 0. if anda else fase
        corpo = rumo + sum(d * float(curva_do_giro(t - t0, tp, ms)) for t0, _, d, tp, ms in giros)
        torce = sum(d * float(curva_do_giro(t + adi / 1000 - t0, tp, ms) - curva_do_giro(t - t0, tp, ms)) for t0, adi, d, tp, ms in giros)
        alvo = 1. if anda else 0.
        u = 1. if mistura <= 0 else min(max(t - t_m, 0) * 1000 / mistura, 1)
        u = u if tipo_mistura == 'reta' else u * u * (3 - 2 * u)
        w = w0 + (alvo - w0) * u
        a_ = np.radians(cam_r)
        if anda and q:
            x, y = x + vel / fps * np.sin(a_), y - vel / fps * np.cos(a_)
        fase, fase_i = fase + fr * cad / fps, fase_i + fi / fps
        A, B = b.local(para, fase_i), b.local(corre, fase)
        L = B if w >= 1 else A if w <= 0 else (A[0] * (1 - w) + B[0] * w, slerp(A[1], B[1], w), A[2] * (1 - w) + B[2] * w)
        P = no_chao(b.malha(L, giro=(('Spine1', torce),) if abs(torce) > .1 else ()), x, y, corpo)
        im = chao.copy()
        S = P * [1, 1, 0] + P[:, 2:] * [.35, -.12, 0]                              # sombra chapada no chão
        u0, v0, _ = C.cam.tela(np.array([x, y, 1.]))
        o = (int(u0) - 200, int(v0) - 200, 400, 1)
        fat = (slice(max(o[1], 0), max(o[1] + 400, 0)), slice(max(o[0], 0), max(o[0] + 400, 0)))
        cor, a = desenhar(C.cam, b, P, o)
        _, s = desenhar(C.cam, b, S, o)
        z = im[fat]
        ry, rx = fat[0].start - o[1], fat[1].start - o[0]
        s, a, cor = (q_[ry:ry + z.shape[0], rx:rx + z.shape[1]] for q_ in (s, a, cor))
        z[:] = z * (1 - .5 * s[..., None])
        z[:] = z * (1 - a[..., None]) + cor * .92 * a[..., None] + 4 * a[..., None]
        p.stdin.write((im + g.normal(0, 1.5, im.shape)).clip(0, 255).astype('u1').tobytes())
        V.append((q, x, y, corpo, cam_r, w, fase, torce))
    p.stdin.close()
    p.wait()
    (PASTA / 'trilhas' / f'{nome}.verdade.json').write_text(json.dumps(V))
    np.save(PASTA / f'fundo_{nome}_0_1_{T.k}.npy', T.fundo.astype('u1'))
    return V


# ------------------------------------------------------------------------------------------------------------------ juntar tudo
def baixar(url, t0=None, t1=None):
    """Só o trecho, 1080p60 quando houver, sem conta nem cookie. O arquivo começa em t0: todos os tempos daqui em diante contam dele. Endereço .mp4 da Riot: copia inteiro."""
    import subprocess
    import sys
    import urllib.request
    (PASTA / 'fontes').mkdir(parents=True, exist_ok=True)
    if url.endswith('.mp4'):
        g = PASTA / 'fontes' / Path(url).name.replace('ability_', '')
        g.write_bytes(urllib.request.urlopen(url, timeout=60).read())
        return g
    g = PASTA / 'fontes' / f"{url.split('v=')[-1][:11]}.mp4"
    subprocess.run([sys.executable, '-m', 'yt_dlp', '--no-cookies', '-f', 'bv*[height=1080][fps=60][vcodec^=avc1]/bv*[height<=1080]', '--download-sections', f'*{t0}-{t1}', '--force-keyframes-at-cuts',
                    '--merge-output-format', 'mp4', '-o', str(g), url], check=True)
    return g


def _partes(g):
    """'VIDEO_t0_t1.fino.json' -> (video, t0, t1)"""
    a = g.name.split('.fino')[0].rsplit('_', 2)
    return a[0], float(a[1]), float(a[2])


def guardar(video, t0, t1, chave, valor):
    """Anota em trilhas/VIDEO_t0_t1.mais.json o que `mistura` e `tronco` mediram."""
    g = PASTA / 'trilhas' / f'{video}_{t0:g}_{t1:g}.mais.json'
    d = json.loads(g.read_text()) if g.exists() else {}
    d[chave] = valor
    g.write_text(json.dumps(d))


def viradas(r, linha, fps, extra=()):
    """Cada virada de um trecho refinado, uma vez só: a resposta de uma ordem, ou de até três seguidas quando isso explica bem melhor."""
    u, ev = fps / 60, []
    for c in sorted({round(k['q0']) for k in quinas(r, fps)} | {round(e[0] - 4 * u) for e in eventos(linha, fps=fps)} | set(extra)):
        x, y = (degraus(r, fps, c - 14 * u, c + 22 * u, maximo=m) for m in (1, 3))
        if not x:
            continue
        z = y if y['erro'] < .6 * x['erro'] and min(abs(p[1]) for p in y['passos']) >= 14 else x
        k = max(z['passos'], key=lambda p: abs(p[1]))
        q = [w['q0'] for w in quinas(r, fps) if abs(w['q0'] - k[0]) < 5 * u]
        ev.append(dict(quadro=k[0], graus=k[1], tau=z['tau'], erro=z['erro'], rel=round(z['erro'] / abs(k[1]), 3), n=z['n'], ordens=z['passos'], atraso=round((k[0] - q[0]) / fps * 1000) if q else None))
    s = []
    for e in sorted(ev, key=lambda e: e['rel']):
        if all(abs(e['quadro'] - a['quadro']) > 9 * u for a in s):
            s.append(e)
    return s


def continuidade(r, fps, q0, boneco):
    """Salto da fase do clipe de corrida na virada (quadros do clipe): zero = o clipe segue como se nada fosse. None se o clipe muda ou a fase não é firme."""
    u, L = fps / 60, [l for l, k in zip(r, bons(r, .3)) if k]
    lados = [[l for l in L if a <= l[0] <= b] for a, b in ((q0 - 26 * u, q0 - u), (q0 + 6 * u, q0 + 34 * u))]
    n = [max({l[5] for l in X}, key=lambda z: sum(l[5] == z for l in X)) if X else None for X in lados]
    if n[0] != n[1] or n[0] is None or 'dle' in n[0] or n[0] not in boneco.arq:
        return None
    N, nat, f = max(1, len(boneco.clipe(n[0])[0]) - 1), boneco.clipe(n[0])[3] / fps, []
    for X in lados:
        z = np.exp(2j * np.pi * np.array([(l[6] - (l[0] - q0) * nat) / N for l in X if l[5] == n[0]])).mean()
        if abs(z) < .97 or len(X) < 6:
            return None
        f.append(np.angle(z) / 2 / np.pi * N)
    return dict(clipe=n[0], salto=round(float((f[1] - f[0] + N / 2) % N - N / 2), 1), duracao=N)


def leis_do_giro(r, fps, z):
    """`formas` aplicada a uma virada de uma ordem só -> {forma: erro médio em graus}"""
    u = fps / 60
    L = [l for l, k in zip(r, bons(r, .36)) if k and z['quadro'] - 14 * u <= l[0] <= z['quadro'] + 22 * u]
    g = np.degrees(np.unwrap(np.radians([l[4] for l in L])))
    ini = np.median([a for a, l in zip(g, L) if l[0] <= z['quadro'] - u])
    return {n: x[0] for n, x in formas([((l[0] - z['quadro']) / fps * 1000, (a - ini) / z['graus']) for l, a in zip(L, g)], z['graus']).items()}


def subida(pesos_, fps):
    """Duração e forma da mistura: do último peso abaixo de 0,1 ao primeiro acima de 0,95. -> dict(ms, reta, suave = erro médio de cada forma, n) ou None se não for subida limpa"""
    q, w = np.array([p[:2] for p in pesos_], float).T
    alto = np.flatnonzero(w >= .95)
    for f in alto:
        ini = np.flatnonzero(w[:f] <= .1)
        i = ini[-1] if len(ini) else 0
        if f - i >= 4 and w[i] < .3 and np.diff(w[i:f + 1]).min() > -.06:
            break
    else:
        return None
    from scipy.optimize import minimize
    a, b = max(0, i - 3), min(len(q), f + 4)
    t, y, r = (q[a:b] - q[i]) / fps * 1000, w[a:b], {}
    for n, g in (('reta', lambda u: u), ('suave', lambda u: u * u * (3 - 2 * u))):
        J = lambda p: np.abs(g(np.clip((t - p[0]) / max(p[1], 5), 0, 1)) - y).mean()
        r[n] = min((minimize(J, z, method='Nelder-Mead') for z in ((0, 100), (0, 200), (-30, 250))), key=lambda o: o.fun)
    return dict(ms=round(float(r['reta'].x[1])), reta=round(float(r['reta'].fun), 3), suave=round(float(r['suave'].fun), 3), ms_suave=round(float(r['suave'].x[1])), n=int(f - i))


def _resumo(v):
    """mediana, erro dela (reamostragem com reposição) e a metade central"""
    v = np.array(v, float)
    m = float(np.median(v))
    e = np.random.default_rng(0).choice(v, (4000, len(v)))
    return round(m, 1), round(float(np.median(e, 1).std()), 1), [round(float(z), 1) for z in np.percentile(v, (25, 75))]


def prova():
    """Lê os sintéticos já refinados e compara com a verdade gravada."""
    r_, tr = {}, PASTA / 'trilhas'
    ex, ey, eg, tau, tempos, mist, tro = [], [], [], [], [], [], []
    for g in sorted(tr.glob('*@*.fino.json')):
        v, a, b = _partes(g)
        r, V = json.loads(g.read_text()), json.loads((PASTA / 'trilhas' / f'{v}.verdade.json').read_text())
        for l, k in zip(r, bons(r)):
            if k and abs(V[l[0]][7] if len(V[l[0]]) > 7 else 0) < 1:
                ex.append(np.hypot(l[2] - V[l[0]][1], l[3] - V[l[0]][2]) * 100)
                eg.append(abs(float(dif(l[4], V[l[0]][3]))))
        for q0, graus, tipo, ms in PROVA[v[:2]]:
            ks = [k for k in quinas(r, 60) if abs(k['q0'] - q0) < 4]
            z = ks and giro(r, 60, ks[0])
            if z and None not in (z['t10'], z['t90']):
                t = np.arange(0, 900, .25)
                c = curva_do_giro(t / 1000, tipo, ms)
                tempos.append(dict(graus=graus, lei=tipo, ms=ms, t10_90_real=round(float(max(16.7 * .8, np.interp(.9, c, t) - np.interp(.1, c, t)))), t10_90_lido=round(z['t90'] - z['t10'])))
            if tipo == 'exp':
                x = degraus(r, 60, q0 - 14, q0 + 22, maximo=1)
                tau.append((ms, x['tau']))
        m = tr / g.name.replace('.fino', '.mais')
        for k, x in (json.loads(m.read_text()) if m.exists() else {}).items():
            if k.startswith('mistura') and subida(x['pesos'], 60):
                mist.append(dict(real=100 if v[:2] == 's1' else 200, forma='reta' if v[:2] == 's1' else 'suave', **subida(x['pesos'], 60)))
            if k.startswith('tronco'):
                tro.append(dict(real=ADIANTA[round(float(k.split(':')[1]))], lido=x['tronco'], meia=x['meia'], cabeca=x['cabeca']))
    r_['posicao_cm'] = dict(mediana=round(float(np.median(ex)), 1), p90=round(float(np.percentile(ex, 90)), 1))
    r_['rumo_graus'] = dict(mediana=round(float(np.median(eg)), 1), p90=round(float(np.percentile(eg, 90)), 1))
    r_['constante_exp_ms'] = dict(pares_real_lido=tau, erro_mediano=round(float(np.median([abs(a - b) for a, b in tau])), 1))
    r_['t10_90_ms'] = dict(casos=tempos, erro_mediano=round(float(np.median([abs(c['t10_90_real'] - c['t10_90_lido']) for c in tempos]))), pior=max(abs(c['t10_90_real'] - c['t10_90_lido']) for c in tempos))
    r_['mistura_ms'], r_['tronco_ms'] = mist, tro
    return r_

# verdade das cenas de `sintetico` 1, 2 e 3: (quadro da ordem, graus, lei, ms)
PROVA = {'s1': [(72, 90, 'reta', 150), (120, -90, 'estalo', 0), (168, 180, 'reta', 200), (216, 45, 'exp', 60), (264, -135, 'exp', 80), (312, 30, 'reta', 100), (360, 180, 'exp', 50)],
         's2': [(72, 60, 'reta', 80), (114, -180, 'reta', 330), (162, 90, 'exp', 100), (210, -45, 'estalo', 0), (258, -90, 'reta', 50)],
         's3': [(42, 120, 'exp', 45)]}
ADIANTA = {42: 0, 84: 40, 126: -40, 168: 80}
YT = 'https://www.youtube.com/watch?v='
ONDE = {'xB-yOHyLR7I': (YT, (18, 125)), 'j-sEa9sM4Hg': (YT, (80, 190)), '4VpFzQRYSAM': (YT, (18, 130)), 'wwJ2Ar_CxUQ': (YT, (18, 150)), '2PhB88_2370': (YT, (60, 200)), '52pQd4imSWM': (YT, (45, 190)),
        '0086_Q1': ('https://d28xe8vt774jo5.cloudfront.net/champion-abilities/0086/ability_', (0, 5))}
EXTRA = {'0086_Q1': (108,)}                # virada seguida de parada: a busca automática só aceita corrida dos dois lados
# como cada trecho foi medido: vídeo -> (fundo, [(t0, t1, quadros a mais no ajuste fino, misturas, troncos)])
RECEITA = {
    '0086_Q1': (None, [(0, 5, 'tudo', '114', '')]),
    'xB-yOHyLR7I': ((60, 107), [(62.5, 71, '', '', ''), (71, 80, '', '', '4731.7:118 4422.6:-128'), (80, 90, '5374', '', ''), (90, 98, '', '', ''), (98, 106, '', '', '5965.2:141 5944.2:50')]),
    'j-sEa9sM4Hg': ((0, 36), [(0, 11, '567', '', '565.4:182 253.4:157'), (12, 20, '', '', '903.5:151'), (20, 30, '1567', '', '1384.2:159'), (30, 36, '', '', '')]),
    '4VpFzQRYSAM': ((60, 111), [(59.5, 70, '3650 4018 4066 3848', '4066 3848', '4033:-93 3580:-140'), (70, 80, '4573', '', ''), (90, 100, '5898 5596', '5596', '')]),
    'wwJ2Ar_CxUQ': ((58, 84), [(58.5, 70, '3730 3582', '', '3668:-98'), (70, 84, '4249 4740', '', '4526.8:-68 4873.5:79')]),
    '2PhB88_2370': ((26, 88), [(26, 34, '1735 1758', '', ''), (44, 56, '', '', '3062.7:-120'), (58, 70, '', '', ''), (70, 84, '', '', '')]),
    '52pQd4imSWM': ((23, 60), [(23, 35, '', '', '1824:41 1867:-180'), (35, 47, '2166 2276', '', ''), (47, 60, '3166 3215 2919 2955', '', '')]),
    's1@xB-yOHyLR7I': ((0, 1), [(0, 7.6, 'tudo', '24:RAW_Idle1:RAW_Run 408:RAW_Run:RAW_Idle1', '')]),
    's2@j-sEa9sM4Hg': ((0, 1), [(0, 6.7, 'tudo', '24:Idle1_Base:Run_Base', '')]),
    's3@xB-yOHyLR7I': ((0, 1), [(0, 4.6, '226 238', '', '42:120 84:-170 126:90 168:150')])}
SEM_SUCESSO = [
    dict(tentativa='vídeos curtos de habilidade da Riot (40 baixados, 10 campeões)', motivo='quase todos com o campeão parado ou só conjurando; só o Q do Garen tem corrida, virada e parada (30 fps, 720p)'),
    dict(tentativa='Irelia (Spirit Blossom)', motivo='o efeito da skin cobre o corpo; o casamento não separa o campeão do efeito'),
    dict(tentativa='Gwen (Faerie Court)', motivo='só um trecho de teste foi baixado; não medida por limite de tempo'),
    dict(tentativa="K'Sante e Kayle", motivo='têm clipe de Turn; não foram medidos (limite de disco e tempo)'),
    dict(tentativa='mistura parado/corrida de Hecarim, Mundo, Ashe, Garen oficial e uma terceira da Lux', motivo='os pesos não formam subida limpa: silhueta parecida entre os clipes, efeito por cima ou outro clipe tocando. No Garen oficial (30 fps) a subida vai de 0,07 a 1 em 6 quadros (200 ms), mas com recuo no meio; não entrou na conta'),
    dict(tentativa='fase e cadência do Hecarim', motivo='quatro patas: a silhueta se repete meia passada depois e a fase salta'),
    dict(tentativa='cadência com outros bônus de velocidade', motivo='só o Q do Garen teve corrida reta e longa o bastante; a lei da aceleração não foi determinada'),
    dict(tentativa='tronco contra quadril em Mundo, Hecarim, Ashe e parte das viradas', motivo='o ajuste não volta ao mesmo instante de início ou o mínimo cai na borda da grade; descartado'),
    dict(tentativa='rumo da cabeça', motivo='na câmera do jogo a cabeça tem poucos pixels; o custo quase não muda em 40 ms'),
    dict(tentativa='tempo entre o clique e o começo do giro', motivo='o vídeo não registra a entrada do mouse; medido só contra a mudança do caminho'),
    dict(tentativa='física de tempo real (capas, caudas)', motivo='não isolada: pano e cauda entram no resíduo do casamento'),
    dict(tentativa='primeiro desenho do boneco, por pontos', motivo='superfície furada e texturas trocadas; refeito com triângulos, e a distância da câmera ajustada de novo')]


def medir(saida=BASE / 'dados' / 'video.json'):
    """Junta trilhas/*.json em base/dados/video.json. Não precisa mais dos vídeos."""
    tr, M, V, T_, C_, X_, Y_, bon = PASTA / 'trilhas', [], [], [], [], [], [], {}
    for g in sorted(tr.glob('*.fino.json')):
        v, a, b = _partes(g)
        if '@' in v:
            continue
        r, G = json.loads(g.read_text()), json.loads((tr / g.name.replace('.fino', '.grossa')).read_text())
        fps, c = G['fps'], VIDEOS[v]
        onde = f"{c['ch']} {v} {a:g}-{b:g}s"
        if v not in bon:
            bon[v] = Boneco(c['ch'], c['sk'])
        for z in viradas(r, G['linha'], fps, EXTRA.get(v, ())):
            limpa = len(z['ordens']) == 1 and abs(z['graus']) >= 90 and z['rel'] < .04 and 8 < z['tau'] < 109
            T_.append(dict(z, campeao=c['ch'], onde=onde, fps=fps, fase=continuidade(r, fps, z['quadro'], bon[v]), leis=leis_do_giro(r, fps, z) if limpa else None))
        for z in cadencia(r, fps, bon[v], minimo=24 * fps / 60):
            if 'dle' not in z['clipe'] and 2.8 < z['vel'] < 6 and z['erro'] < .7 and z['razao'] > .6 and not (c['ch'] == 'hecarim'):
                C_.append(dict(z, campeao=c['ch'], onde=onde, voltas=round(z['ritmo'] / max(1, len(bon[v].clipe(z['clipe'])[0]) - 1), 2)))
        m = tr / g.name.replace('.fino', '.mais')
        for k, x in (json.loads(m.read_text()) if m.exists() else {}).items():
            if k.startswith('mistura'):
                s = subida(x['pesos'], fps)
                if s and np.median([p[2] for p in x['pesos']]) < .85 and s['reta'] < .06:
                    X_.append(dict(s, campeao=c['ch'], de=x['de'], para=x['para'], quadro=k.split(':')[1], onde=onde))
            if k.startswith('tronco'):
                q = float(k.split(':')[1])
                if x and x['meia'] and abs(x['inicio'] - q) < 1.1 and 25 < x['tau'] < 60 and min(x['custos'].values()) < .62 and abs(x['tronco']) < 50:
                    Y_.append(dict(campeao=c['ch'], quadro=q, **{z: x[z] for z in ('tronco', 'meia', 'cabeca', 'meia_cabeca', 'tau')}, onde=onde))
    lim = [z for z in T_ if z['rel'] < .06 and abs(z['graus']) >= 14 and 8 < z['tau'] < 109 and z['n'] >= 20 * z['fps'] / 60]
    P = prova()
    e_tau = P['constante_exp_ms']['erro_mediano']

    def poe(nome, v, unidade, como, onde, minimo=0., extra=None):
        m, inc, iq = _resumo(v)
        M.append(dict(nome=nome, valor=m, incerteza=round(float(np.hypot(inc, minimo)), 1), unidade=unidade, n=len(v), origem='estimado', como=como, onde=onde, meio_50=iq, **(extra or {})))
    faixa = lambda a, b: [z for z in lim if a <= abs(z['graus']) < b]
    lugares = lambda L: sorted({z['onde'] for z in L})
    exp = 'rumo do corpo quadro a quadro; ajuste de falta(t) = A·exp(-t/constante), com 1 a 3 ordens'
    poe('constante de tempo do giro do corpo', [z['tau'] for z in lim], 'ms', exp, lugares(lim), e_tau, dict(casos=[{k: z[k] for k in ('campeao', 'graus', 'tau', 'rel', 'ordens', 'atraso', 'quadro', 'fase', 'leis', 'fps')} for z in lim]))
    for n, a, b in (('até 60°', 14, 60), ('60 a 110°', 60, 110), ('110 a 180°', 110, 400)):
        if faixa(a, b):
            poe(f'constante do giro, viradas de {n}', [z['tau'] for z in faixa(a, b)], 'ms', exp, lugares(faixa(a, b)), e_tau)
    for ch in sorted({z['campeao'] for z in lim}):
        L = [z for z in lim if z['campeao'] == ch]
        poe(f'constante do giro, {ch}', [z['tau'] for z in L], 'ms', exp, lugares(L), e_tau)
    LI = [z for z in lim if z['leis'] and z['leis']['exp'] < 8]
    if LI:
        poe('constante do giro, só viradas limpas (uma ordem, 90° ou mais)', [z['tau'] for z in LI], 'ms', exp, lugares(LI), e_tau)
        M.insert(0, M.pop())
        LI = [z for z in LI if z['leis']['exp'] < 2]                                # só onde o ruído deixa separar as formas
        for n, t in (('reta', 'velocidade constante'), ('suave', 'curva suave'), ('exp', 'exponencial')):
            poe(f'erro da forma do giro: {t}', [z['leis'][n] for z in LI], 'graus', 'erro médio absoluto da melhor curva de cada forma', lugares(LI))
    for ch in sorted({z['campeao'] for z in lim}):
        F = [z for z in lim if z['fase'] and z['campeao'] == ch != 'hecarim' and z['rel'] < .04 and z['tau'] < 70]
        if F:
            poe(f'salto da fase da corrida na virada, {ch}', [z['fase']['salto'] for z in F], 'quadros do clipe', 'fase antes e depois, prolongada na cadência do arquivo', lugares(F), .7, dict(casos=[dict(quadro=z['quadro'], **z['fase']) for z in F]))
    k = M[0]
    M.append(dict(nome='tempo de 10 a 90 % do giro', valor=round(k['valor'] * np.log(9)), incerteza=round(k['incerteza'] * np.log(9)), unidade='ms', n=k['n'], origem='estimado', como='constante x ln 9', onde=k['onde']))
    A = [z['atraso'] for z in lim if z['atraso'] is not None and len(z['ordens']) == 1]
    if A:
        poe('início do giro do corpo contra a mudança do caminho', A, 'ms', 'instante do ajuste menos a quina de duas retas da posição', lugares([z for z in lim if z['atraso'] is not None]), 17)
    if Y_:
        poe('tronco chega antes do quadril (positivo = antes)', [z['tronco'] for z in Y_], 'ms', 'uma curva para o quadril e a mesma deslocada para o tronco; menor custo em 17 quadros', lugares(Y_), 15, dict(casos=Y_))
        poe('cabeça chega antes do tronco (positivo = antes)', [z['cabeca'] for z in Y_], 'ms', 'igual, com o tronco fixo', lugares(Y_), 50)
    if X_:
        poe('duração da mistura parado/corrida sem tabela no grafo', [z['ms'] for z in X_], 'ms', 'peso entre os dois clipes, quadro a quadro; reta ajustada', lugares(X_), 15, dict(casos=X_))
        poe('forma da mistura: erro da curva suave / erro da reta (acima de 1 = reta)', [z['suave'] / z['reta'] for z in X_], 'vezes', 'erro médio absoluto dos dois ajustes ao peso', lugares(X_), .3)
    lento, rapido = [z for z in C_ if z['clipe'] != 'Run_Spell1'], [z for z in C_ if z['clipe'] == 'Run_Spell1']
    if lento:
        poe('cadência da corrida na velocidade base / cadência do .anm', [z['razao'] for z in lento], 'vezes', 'inclinação da fase do clipe contra o tempo, em reta', lugares(lento), .03, dict(casos=lento))
        M[-1].update(valor=round(float(np.median([z['razao'] for z in lento])), 2), incerteza=.04)
    if rapido:
        M.append(dict(nome='cadência da corrida com bônus de velocidade (Q do Garen) / .anm', valor=round(float(np.median([z['razao'] for z in rapido])), 2), incerteza=.05, unidade='vezes', n=len(rapido), origem='estimado', como='igual', onde=lugares(rapido), casos=rapido))
    S = [z for z in lim if len(z['ordens']) > 1]
    if S:
        d = [(b[0] - a[0]) / z['fps'] * 1000 for z in S for a, b in zip(z['ordens'], z['ordens'][1:])]
        poe('intervalo entre ordens seguidas que o corpo já respondeu separadamente', d, 'ms', 'tempo entre os degraus do ajuste', lugares(S), 8, dict(casos=[dict(campeao=z['campeao'], ordens=z['ordens'], tau=z['tau']) for z in S]))
    for v, c in VIDEOS.items():
        G = [json.loads(g.read_text()) for g in sorted(tr.glob(f'{v}_*.grossa.json')) if '@' not in g.name]
        if G:
            pre, (a, b) = ONDE[v]
            V.append(dict(url=pre + v + ('.mp4' if v[:2] == '00' else ''), campeao=c['ch'], skin=c['sk'], fps=round(G[0]['fps'], 2), resolucao=G[0]['res'], trecho=f'{a}-{b} s do original', medidos=[f"{g['t0']:g}-{g['t1']:g} s do trecho" for g in G]))
    saida.write_text(json.dumps(dict(videos=V, medidas=M, validacao=P, tentativas_sem_sucesso=SEM_SUCESSO), ensure_ascii=False, indent=1))
    return M

def comando(*a):
    """Um passo de linha de comando: seguir, refinar, mistura ou tronco."""
    v, t0, t1 = a[1], float(a[2]), float(a[3])
    if a[0] == 'seguir':
        d = seguir(v, t0, t1, bg=tuple(float(q) for q in a[4:6]) or None)
        for l in d['linha']:
            print(l[0], *(round(float(q), 2) for q in l[1:5]), l[5], round(l[6], 1))
        return
    d = _de_pickle(v, t0, t1)
    if a[0] == 'refinar':
        for l in refinar(d, so=None if a[4:] == ('tudo',) else [(q - 24, q + 36) for q in [e[0] for e in eventos(d['linha'])] + [int(z) for z in a[4:]]]):
            print(l[0], *(round(float(q), 2) for q in l[1:5]), l[5], round(l[6], 1))
        return
    T, C = aberto(d)
    r = json.loads((PASTA / 'trilhas' / f'{v}_{t0:g}_{t1:g}.fino.json').read_text())
    for z in a[4:]:
        q, *c = z.split(':')
        x = mistura(T, C, r, int(q), *[k or None for k in c]) if a[0] == 'mistura' else adiantamento(T, C, r, round(float(q)), float(c[0]))
        print(z, x)
        if x:
            guardar(v, t0, t1, f'{a[0]}:{q}', x)


def tudo(*quais):
    """Do endereço às medidas, na RECEITA. Cerca de 1 h num núcleo; dá para dividir por vídeo. Os sintéticos vêm de `sintetico 1 2 3`."""
    for v in quais or RECEITA:
        bg, trechos = RECEITA[v]
        if not (PASTA / 'fontes' / f'{v}.mp4').exists() and v in ONDE:
            pre, (a, b) = ONDE[v]
            baixar(pre + v + ('.mp4' if v[:2] == '00' else ''), a, b)
        for t0, t1, mais, mist, tronco in trechos:
            comando('seguir', v, t0, t1, *(bg or ()))
            comando('refinar', v, t0, t1, *mais.split())
            for n, z in (('mistura', mist), ('tronco', tronco)):
                if z:
                    comando(n, v, t0, t1, *z.split())


AJUDA = """
baixar URL [t0 t1]                      só o trecho, em .cache/base/video/fontes
sintetico 1 2 3                         vídeos falsos com verdade conhecida (nome@origem)
seguir VIDEO t0 t1 [fundo0 fundo1]      busca grossa; o vídeo precisa estar na tabela VIDEOS (campeão, skin, distância da câmera)
refinar VIDEO t0 t1 [tudo | quadro ...] ajuste fino em volta das viradas (e dos quadros pedidos)
mistura VIDEO t0 t1 quadro[:de:para]    peso entre dois clipes em volta de um quadro
tronco VIDEO t0 t1 quadro:graus         o tronco chega antes ou depois do quadril?
tudo [VIDEO ...]                        os passos acima, do endereço ao fim, como na RECEITA
medir                                   junta tudo em base/dados/video.json
"""

if __name__ == '__main__':
    import sys
    a = sys.argv[1:]
    if a[:1] == ['baixar']:
        print(baixar(*a[1:]))
    if a and a[0] in ('seguir', 'refinar', 'mistura', 'tronco'):
        comando(*a)
    if a[:1] == ['tudo']:
        tudo(*a[1:])
    if a[:1] == ['medir']:
        for m in medir():
            print(m['nome'], m['valor'], '±', m['incerteza'], m['unidade'], 'n', m['n'])
    if not a or a[0] in ('--ajuda', '-h'):
        print(__doc__, AJUDA)
    if a[:1] == ['sintetico']:                                                      # três cenas com verdade conhecida
        E1 = [(.4, 'anda'), (1.2, 'vira', 90, 'reta', 150), (2., 'vira', -90, 'estalo', 0), (2.8, 'vira', 180, 'reta', 200), (3.6, 'vira', 45, 'exp', 60), (4.4, 'vira', -135, 'exp', 80),
              (5.2, 'vira', 30, 'reta', 100), (6., 'vira', 180, 'exp', 50), (6.8, 'para'), (7.6, 'fim')]
        E2 = [(.4, 'anda'), (1.2, 'vira', 60, 'reta', 80), (1.9, 'vira', -180, 'reta', 330), (2.7, 'vira', 90, 'exp', 100), (3.5, 'vira', -45, 'estalo', 0), (4.3, 'vira', -90, 'reta', 50),
              (5.1, 'para'), (5.9, 'anda'), (6.7, 'fim')]
        E3 = [(.1, 'anda'), (.7, 'vira', 120, 'exp', 45, 0), (1.4, 'vira', -170, 'exp', 45, 40), (2.1, 'vira', 90, 'exp', 45, -40), (2.8, 'vira', 150, 'exp', 45, 80), (3.5, 'vira', -40, 'exp', 45, 0),
              (3.7, 'vira', -35, 'exp', 45, 0), (3.85, 'vira', 60, 'exp', 45, 0), (4.6, 'fim')]                         # tronco adiantado e cliques seguidos
        if '3' in a[1:]:
            sintetico('xB-yOHyLR7I', 's3', E3, x=-4., y=0., corre='RAW_Run', para='RAW_Idle1', bg=(60, 107), mistura=100, semente=3)
        if '1' in a[1:]:
            sintetico('xB-yOHyLR7I', 's1', E1, x=-4., y=0., corre='RAW_Run', para='RAW_Idle1', bg=(60, 107), mistura=100)
        if '2' in a[1:]:
            sintetico('j-sEa9sM4Hg', 's2', E2, x=-4., y=-.5, corre='Run_Base', para='Idle1_Base', bg=(0, 36), mistura=200, tipo_mistura='suave', cad=1.25, semente=2)
