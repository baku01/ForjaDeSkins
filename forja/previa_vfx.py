"""Prévia de efeitos sem abrir o jogo: `./f vfx NOME Q_tar E_cas --quadros 6` -> original em cima, novo embaixo.

Aproxima emissores: quadrados virados para a câmera ou deitados, malhas .scb, folhas de quadros, UV que rola, curvas de cor e tamanho,
erosão, soma e alfa, distorção, efeitos filhos, malha presa ao personagem (em pose parada) e rastros, na câmera do jogo. Sistema com rastro
VOA a `VOO` unidades por segundo, como um projétil. Serve para comparar leitura, massa e cor; o tempo exato e o brilho final são do jogo.
"""
from types import SimpleNamespace
import numpy as np
from PIL import Image, ImageDraw
from . import efeitos as ef, folhas, formatos as fm, grafo, inventario as iv
from .formas import grade
from .formatos import H, campo, valor
from .pintura import ruido
from .formatos import ler_scb, nu

VOO = 1700.                                                              # velocidade do shuriken do Q
CHAO = (.26, .31, .21)                                                   # meio da faixa de valor que a Riot dá ao cenário (7 a 43 %)
ANG = np.radians(56)
OLHO = np.array([[1, 0, 0], [0, np.cos(ANG), -np.sin(ANG)], [0, np.sin(ANG), np.cos(ANG)]])        # x direita, y tela, z para a câmera (jogo: y cima)


def _em(f, t, n, padrao, rng=None):
    """Valor de um ValueX no tempo t 0..1, com o sorteio das tabelas de probabilidade."""
    if f is None:
        return np.array(padrao, float)
    if not isinstance(f.dado, list) or (f.dado and not hasattr(f.dado[0], 'dado')):
        return np.resize(np.array(f.dado, float), n)
    v, d = valor(f, 'constantValue'), campo(f, 'dynamics')
    v = np.array(padrao, float) if v is None else np.resize(np.array(v, float), n)
    if d is not None and isinstance(d.dado, list):
        if valor(d, 'times') and valor(d, 'values'):
            T, V = np.array(valor(d, 'times'), float), np.array(valor(d, 'values'), float).reshape(len(valor(d, 'times')), -1)
            v = np.array([np.interp(t, T, V[:, k]) for k in range(V.shape[1])])
        for k, q in enumerate(valor(d, 'probabilityTables') or []):
            if rng is not None and k < len(v) and isinstance(q.dado, list) and valor(q, 'keyTimes'):
                v[k] *= np.interp(rng.random(), valor(q, 'keyTimes'), valor(q, 'keyValues'))
    return v


def _giro(g):
    a, b, c = np.radians(g)
    x = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    y = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    z = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return y @ x @ z


RASTRO = (H('VfxPrimitiveCameraTrail'), H('VfxPrimitiveArbitraryTrail'))


class Previa:
    def __init__(self, proj, original=False, modelo='principal'):
        self.le, self.S, self.tex, self.fora = (proj.orig if original else proj.novo), {}, {}, set()
        self.fundura = None                                              # profundidade do corpo por pixel, quando há corpo na cena
        self.orig, self.O, self.proj, self.modelo, self.original, self.filhos, self.corpo = proj.orig, {}, proj, modelo, original, {}, None
        for onde, o in ((self.S, original), (self.O, True)):
            for _, b in (x for m in dict.fromkeys(('principal', modelo)) for x in iv.bins(proj, o, m)):      # os efeitos da sombra e do clone moram nos arquivos do campeão
                for e in b.entradas:
                    if e.classe == H('ResourceResolver'):
                        self.filhos.update({k: v for k, v in valor(e, 'resourceMap') or []})
                self.filhos.update({e.hash: valor(e, 'particleName') for e in ef.sistemas(b)})
                for s in ef.sistemas(b):
                    onde[valor(s, 'particleName')] = [e for k in ('complexEmitterDefinitionData', 'simpleEmitterDefinitionData') for e in valor(s, k) or []]

    def textura(self, rel):
        rel = (rel or '').lower()
        if rel not in self.tex:
            p = self.le(rel) if rel else None
            if p is None or not p.exists():
                a = np.ones((4, 4, 4))                                 # rampas partilhadas da Riot: neutra
            else:
                a = fm.ler_tex(p).astype(float) / 255
                a = np.dstack([a, np.ones(a.shape[:2])]) if a.shape[-1] == 3 else a
            self.tex[rel] = a
        return self.tex[rel]

    def _existe(self, rel, k, nome):
        """Textura que nem o original tem extraída (outra skin, base) não se compara: some dos dois lados."""
        velha = valor(self.O[nome][k], 'texture') if nome in self.O and k < len(self.O[nome]) else None
        if rel and self.le(rel.lower()).exists() and not self.orig(rel.lower()).exists() and rel != velha:
            return True                                                    # textura criada pela skin: sempre aparece
        return bool(rel) and self.orig(rel.lower()).exists()

    def _amostra(self, rel, uv, vira=True):
        a = self.textura(rel)
        h, w = a.shape[:2]
        x, y = uv[:, 0] * w - .5, uv[:, 1] * h - .5
        i, j = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = (x - i)[:, None], (y - j)[:, None]
        if vira:
            i0, i1, j0, j1 = i % w, (i + 1) % w, j % h, (j + 1) % h
        else:
            i0, i1, j0, j1 = np.clip(i, 0, w - 1), np.clip(i + 1, 0, w - 1), np.clip(j, 0, h - 1), np.clip(j + 1, 0, h - 1)
        return (a[j0, i0] * (1 - fx) + a[j0, i1] * fx) * (1 - fy) + (a[j1, i0] * (1 - fx) + a[j1, i1] * fx) * fy

    def particulas(self, k, e, t):
        """Partículas vivas do emissor k no instante t: [(idade 0..1, posição, semente)]."""
        r = np.random.default_rng(1000 + k)
        t = t - (valor(e, 'timeBeforeFirstEmission') or 0)
        vida = float(_em(campo(e, 'particleLifetime'), 0, 1, [1.])[0])
        dura = valor(e, 'lifetime')
        dura = 1e9 if dura is None or np.ravel(dura)[0] < 0 else float(np.ravel(dura)[0])
        taxa = float(_em(campo(e, 'rate'), 0, 1, [1.])[0])
        nasc = [0.] * int(np.clip(round(taxa), 1, 80)) if valor(e, 'isSingleParticle') else list(np.arange(0, min(dura, max(t, 0) + 1e-6), 1 / max(taxa, .1))[:160])
        for b in nasc:
            q = np.random.default_rng(r.integers(1 << 31))
            i = t - b
            if i < 0 or (vida > 0 and i > vida):
                continue
            u = min(b / dura, 1) if dura < 1e8 else 0
            forma, p = campo(e, 'SpawnShape'), _em(campo(e, 'EmitterPosition'), u, 3, [0, 0, 0.])
            if forma is not None and isinstance(forma.dado, list):
                d = campo(forma, 'emitOffset')
                p = p + _em(d, u, 3, [0, 0, 0.], q)
                raio = [x.dado for x in forma.dado if isinstance(x.dado, float) and x.dado > 1]
                if d is None and raio:                                 # cilindro/esfera: nasce em volta
                    a = q.uniform(0, 2 * np.pi)
                    p = p + raio[0] * np.array([np.cos(a), 0, np.sin(a)])
            v = _em(campo(e, 'birthVelocity'), u, 3, [0, 0, 0.], q)
            arr = np.maximum(_em(campo(e, 'birthDrag'), u, 3, [0, 0, 0.]), 1e-3)
            p = p + v * (1 - np.exp(-arr * i)) / arr + .5 * _em(campo(e, 'worldAcceleration'), 0, 3, [0, 0, 0.]) * i * i
            yield (i / vida if vida > 0 else 0.), i, u, p, q

    def voa(self, nome):
        """Sistema com rastro é de coisa que anda: projétil, corrida, avanço."""
        return any(self._classe(e) in RASTRO for e in self.S[nome])

    @staticmethod
    def _classe(e):
        pr = campo(e, 'primitive')
        return pr.classe if pr is not None else 0

    def _filhos(self, e):
        f = campo(e, 'childParticleSetDefinition')
        for q in fm.percorrer(f) if f is not None else ():
            if q.hash == H('effectKey'):
                v = self.filhos.get(q.dado)
                v = self.filhos.get(v, v)
                if v in self.S:
                    yield v

    def quadro(self, nome, t, px=300, larg=700., fundo=CHAO, centro=(0, 90, 0), img=None, onde=(0, 0, 0), voa=None, nivel=0, lugar=None):
        """lugar(idade em s, preso) -> (giro 3x3, posição) de onde a partícula nasceu ou está: osso que se mexe, projétil (ver `cena`)."""
        if img is None:
            img = np.ones((px, px, 3)) * fundo
            Y = grade(px, px)
            img *= (.9 + .25 * ruido(np.stack([*Y, 0 * Y[0]], -1), 7, 4, 3))[..., None]
        voa = self.voa(nome) if voa is None else voa
        anda = np.array([VOO, 0, 0.]) if voa else np.zeros(3)          # voa para a direita; a câmera acompanha
        vira = _giro((0, 90, 0)) if voa else np.eye(3)                  # frente do projétil (+Z) -> direita
        lugar = lugar or (lambda idade, preso, onde=np.array(onde, float): (vira, onde if preso else onde - anda * idade))
        for _, k, e in sorted(((valor(e, 'pass') or 0, k, e) for k, e in enumerate(self.S[nome])), key=lambda x: x[:2]):
            if valor(e, 'disabled'):
                continue
            pr, c = campo(e, 'primitive'), self._classe(e)
            if not self._existe(valor(e, 'texture'), k, nome) and c != H('VfxPrimitiveAttachedMesh'):
                self.fora.add((nome, valor(e, 'emitterName')))
                continue
            preso = float(_em(campo(e, 'bindWeight'), 0, 1, [0.])[0]) > 0 or voa and nivel == 0 and c == 0 and bool(valor(e, 'isSingleParticle'))
            P = list(self.particulas(k, e, t))
            for f in self._filhos(e) if nivel < 1 else ():
                self.quadro(f, t, px, larg, centro=centro, img=img, onde=onde, voa=voa, nivel=nivel + 1, lugar=lugar)
            if c in RASTRO:
                self._rastro(img, e, P, lugar, centro, px, larg)
                continue
            if c == H('VfxPrimitiveAttachedMesh'):
                self._preso(img, e, P, centro, px, larg)
                continue
            for vida, seg, u, p, q in P:
                vira, aqui = lugar(seg, preso)
                p = vira @ p + aqui
                esc = _em(campo(e, 'birthScale0'), u, 3, [1, 1, 1.], q) * (_em(campo(e, 'scale0'), vida, 3, [1, 1, 1.]) if campo(e, 'scale0') else 1)
                if valor(e, 'isUniformScale'):
                    esc = np.full(3, esc[0])
                rot = _em(campo(e, 'birthRotation0'), u, 3, [0, 0, 0.], q) + _em(campo(e, 'birthRotationalVelocity0'), u, 3, [0, 0, 0.], q) * seg
                if c == H('VfxPrimitiveMesh'):
                    rel = next((f.dado for f in fm.percorrer(pr) if isinstance(f.dado, str) and f.dado.lower().endswith('.scb')), None)
                    if not rel:
                        self.fora.add((nome, valor(e, 'emitterName')))
                        continue
                    V, F, uv = self._malha(rel.lower())
                    T, uv = (V[F].reshape(-1, 3) * esc) @ (vira @ _giro(rot)).T + p, uv.reshape(-1, 2)
                    T = (T - centro) @ OLHO.T
                else:
                    Q = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1.]])
                    uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1.]])
                    if c == H('VfxPrimitiveArbitraryQuad'):            # solto no mundo: deitado no chão, girando no eixo vertical
                        g = np.radians(rot[0] if abs(rot[0]) % 90 else rot[1])
                        q2 = Q * esc[:2] @ np.array([[np.cos(g), np.sin(g)], [-np.sin(g), np.cos(g)]])
                        T = (np.c_[q2[:, 0], 0 * q2[:, 0], q2[:, 1]] + p - centro) @ OLHO.T
                    else:
                        g, e2 = np.radians(rot[0]), esc[:2]
                        if valor(e, 'isDirectionOriented'):            # riscos e pingos: o alto do quadrado aponta para onde voa
                            v = _em(campo(e, 'birthVelocity'), u, 3, [0, 0, 0.], np.random.default_rng(int(q.integers(1 << 30)))) + _em(campo(e, 'worldAcceleration'), 0, 3, [0, 0, 0.]) * seg
                            d = vira @ v @ OLHO.T
                            g = np.arctan2(d[1], d[0]) - np.pi / 2 if np.hypot(*d[:2]) > 1 else 0
                            e2 = e2 * [1, max(1, np.linalg.norm(v) * (valor(e, 'directionVelocityScale') or 0))]
                        T = (p - centro) @ OLHO.T + np.c_[Q * e2 @ np.array([[np.cos(g), np.sin(g)], [-np.sin(g), np.cos(g)]]), 0 * Q[:, 0]]
                    T, uv = T[[0, 1, 2, 0, 2, 3]], uv[[0, 1, 2, 0, 2, 3]]
                self._pinta(img, e, T, uv, vida, seg, u, q, px, larg)
        return img

    def _malha(self, rel):
        if rel not in self.tex:
            self.tex[rel] = ler_scb(self.le(rel))
        return self.tex[rel]

    def _rastro(self, img, e, P, lugar, centro, px, larg):
        """Fita que liga os pontos por onde o emissor passou, larga conforme a idade de cada um."""
        P = sorted(P, key=lambda x: x[1])
        if len(P) < 2:
            return
        tr = campo(campo(e, 'primitive'), 'mTrail')
        lad = float(_em(tr and campo(tr, 'mBirthTilingSize'), 0, 3, [500, 0, 0.])[0]) or 500.
        L = [lugar(seg, False) for _, seg, _, _, _ in P]
        c = np.array([(R @ p + o - centro) @ OLHO.T for (R, o), (_, _, _, p, _) in zip(L, P)])
        w = np.array([_em(campo(e, 'birthScale0'), u, 3, [1, 1, 1.])[0] * (_em(campo(e, 'scale0'), v, 3, [1, 1, 1.])[0] if campo(e, 'scale0') else 1) for v, _, u, _, _ in P])
        d = np.gradient(c[:, :2], axis=0)
        d = np.c_[-d[:, 1], d[:, 0]] / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))] / lad
        A, B = c + np.c_[d * w[:, None], 0 * w], c - np.c_[d * w[:, None], 0 * w]
        for i in range(len(P) - 1):
            v, seg, u, _, q = P[i]
            T = np.array([A[i], A[i + 1], B[i + 1], A[i], B[i + 1], B[i]])
            uv = np.array([[s[i], 0], [s[i + 1], 0], [s[i + 1], 1], [s[i], 0], [s[i + 1], 1], [s[i], 1]])
            self._pinta(img, e, T, uv, v, seg, u, q, px, larg)

    def _preso(self, img, e, P, centro, px, larg):
        """Textura sobre o próprio personagem, na pose parada."""
        from .imagens import Modelo
        if self.corpo is None:
            m = Modelo(self.proj, self.modelo, self.original)
            c = self.proj.nome_anim('idle1', self.modelo)
            V, F = m.poses(c, [0])[0] * 100, m.F[m.mostra(c, [0])[0][m.M]]
            self.corpo = np.c_[V[:, 0], V[:, 2], -V[:, 1]], F, m.uv
        V, F, uv = self.corpo
        for v, seg, u, _, q in P:
            self._pinta(img, e, (V[F].reshape(-1, 3) - centro) @ OLHO.T, uv[F].reshape(-1, 2), v, seg, u, q, px, larg)

    def _pinta(self, img, e, T, uv, vida, seg, u, q, px, larg):
        o = np.argsort(T.reshape(-1, 3, 3)[:, :, 2].mean(1))
        T, uv = T.reshape(-1, 3, 3)[o].reshape(-1, 3), uv.reshape(-1, 3, 2)[o].reshape(-1, 2)
        P = np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]
        F = np.arange(len(P), dtype='<i4').reshape(-1, 3)
        ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
        A, onde = nu.rasterizar(ca(P), ca(F, '<i4'), ca(np.c_[uv, T[:, 2]]), 3, px, 0.)
        A, m = np.frombuffer(A, '<f4').reshape(px, px, 3), np.frombuffer(onde, '<i4').reshape(px, px) >= 0
        if self.fundura is not None:
            m = m & (A[..., 2] > self.fundura - 6)
        A = A[..., :2]
        if not m.any():
            return
        w = A[m].astype(float)
        div, n = np.array(valor(e, 'texDiv') or (1, 1), float), valor(e, 'numFrames') or 1
        div[div == 0] = 1                                              # sem folha de quadros, `texDiv` repete (0,5 = duas vezes), estica ou espelha (−1) a textura
        w1, anda = w * _em(campo(e, 'uvScale'), 0, 2, [1, 1.]), _em(campo(e, 'birthUvScrollRate'), u, 2, [0, 0.], q) * seg + _em(campo(e, 'birthUVOffset'), u, 2, [0, 0.], q)
        if n > 1:
            k, (col, lin) = int(q.integers(n)) if valor(e, 'isRandomStartFrame') else int(min(vida * n, n - 1)), np.maximum(div.astype(int), 1)
            w1 = np.clip(w, .01, .99) + [k % col, k // col % lin]
        w1 = w1 / div + anda                                           # rolagem e deslocamento não se dividem (evidência em teste_texdiv_e_divisor_de_uv)
        tx = self._amostra(valor(e, 'texture'), w1, valor(e, 'texAddressModeBase') != 2)
        cor = _em(campo(e, 'birthColor'), u, 4, [1, 1, 1, 1.]) * _em(campo(e, 'Color'), vida, 4, [1, 1, 1, 1.])
        if valor(e, 'particleColorTexture'):
            cor = cor * self._amostra(valor(e, 'particleColorTexture'), np.array([[min(vida, .99), .5]]), False)[0]
        ds = campo(e, 'distortionDefinition')
        if ds is not None:                                             # a normal empurra o que já está desenhado
            n = (self._amostra(valor(ds, 'normalMapTexture'), w1)[:, :2] * 2 - 1) * (valor(ds, 'distortion') or 0) * tx[:, 3:4] * cor[3] * px
            y, x = np.nonzero(m)
            img[m] = img[np.clip((y + n[:, 1]).astype(int), 0, px - 1), np.clip((x + n[:, 0]).astype(int), 0, px - 1)]
            return
        rgb, a = np.clip(tx[:, :3] * cor[:3], 0, 4), np.clip(tx[:, 3] * cor[3], 0, 1)
        er = campo(e, 'alphaErosionDefinition')
        if er is not None and valor(er, 'erosionMapName'):
            z, d = self._amostra(valor(er, 'erosionMapName'), w)[:, 0], float(_em(campo(er, 'erosionDriveCurve'), vida, 1, [0.])[0])
            a = a * np.clip((z - d) / max(valor(er, 'erosionSliceWidth') or .1, .05) + .5, 0, 1) if d > .02 else a
        b, base = valor(e, 'blendMode'), img[m]
        img[m] = np.clip(base * (1 - a[:, None]) + rgb * a[:, None] if b in (1, 3) else base - rgb * a[:, None] if b == 5 else base + rgb * a[:, None], 0, 1)


class Palco:
    """O personagem num clipe, na câmera e nas unidades dos efeitos: corpo desenhado com profundidade e ossos para prender efeito."""

    def __init__(self, proj, clipe, original=False, modelo='principal'):
        from .imagens import Modelo
        from .inspecao import materiais
        self.m, self.clipe, self.proj = Modelo(proj, modelo, original), clipe, proj
        abre = SimpleNamespace(orig=proj.orig if original else proj.novo, rel=proj.rel)         # a escala é a da versão desenhada, não sempre a da Riot
        self.k = 100. * (materiais(abre, modelo).get('escala') or 1.)
        rel = self.m.arquivo(clipe)
        T, R, S, _, _ = fm.ler_anm((proj.orig if original else proj.novo)(rel), self.m.E.sk)
        self.fps = grafo.ritmo(proj, rel, modelo, original)
        self.W, self.rel, self.tex = self.m.E.fk(T, R, S), rel, [np.asarray(Image.open(p).convert('RGB'), float) / 255 for p in self.m.tex]

    @staticmethod
    def _jogo(V):
        return np.stack([V[..., 0], V[..., 2], -V[..., 1]], -1)

    def osso(self, nome, q):
        """(giro 3x3, posição) do osso no quadro q (fracionário), em unidades do jogo."""
        i = next(i for i, n in enumerate(self.m.E.nomes) if n.lower() == nome.lower())
        q = float(np.clip(q, 0, len(self.W) - 1))
        a, b = self.W[int(q), i], self.W[min(int(q) + 1, len(self.W) - 1), i]
        p = a[:3, 3] * (1 - q % 1) + b[:3, 3] * (q % 1)
        from .esqueleto import orto
        J = np.array([[1., 0, 0], [0, 0, 1], [0, -1, 0]])
        return J @ orto(a[None])[0] @ J.T, self._jogo(p) * self.k

    def desenhar(self, q, px, larg, centro, onde=(0, 0, 0), fundo=CHAO):
        """-> (imagem, profundidade por pixel)"""
        q = int(np.clip(round(q), 0, len(self.W) - 1))
        img = np.ones((px, px, 3)) * fundo
        img *= (.9 + .25 * ruido(np.stack([*(Y := grade(px, px)), 0 * Y[0]], -1), 7, 4, 3))[..., None]
        V = self._jogo(self.m.poses(self.clipe, [q])[0]) * self.k + onde
        vis = self.m.mostra(self.clipe, [q])[0][self.m.M]
        F, M = self.m.F[vis], self.m.M[vis]
        fora = V[F][:, :, 1].max(1) > -1                                 # o que está debaixo do chão o terreno do jogo esconde
        F, M = F[fora], M[fora]
        self.pele = V, F, self.m.uv
        T = (V - centro) @ OLHO.T
        n = np.cross(T[F[:, 1]] - T[F[:, 0]], T[F[:, 2]] - T[F[:, 0]])
        luz = np.clip(.72 + .38 * (np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)), 0, 1.1)
        o = np.argsort(T[F][:, :, 2].mean(1))
        F, M, luz = F[o], M[o], luz[o]
        ca = lambda a, t='<f4': np.ascontiguousarray(a, t).tobytes()
        A, dono = nu.rasterizar(ca(np.c_[T[:, 0] / larg + .5, .5 - T[:, 1] / larg]), ca(F, '<i4'), ca(np.c_[self.m.uv, T[:, 2]]), 3, px, 0.)
        A, dono = np.frombuffer(A, '<f4').reshape(px, px, 3), np.frombuffer(dono, '<i4').reshape(px, px)
        for k in np.unique(M):
            y, x = np.nonzero((dono >= 0) & (M[dono] == k))
            t = self.tex[k]
            h, w = t.shape[:2]
            img[y, x] = t[(A[y, x, 1] * h).astype(int) % h, (A[y, x, 0] * w).astype(int) % w] * luz[dono[y, x]][:, None]
        return img, np.where(dono >= 0, A[..., 2], -1e9)


def _projetil(origem, giro, rapidez):
    frente = giro @ np.array([0, 0, 1.])
    return lambda t: (lambda idade, preso: (giro, origem + frente * rapidez * (t if preso else t - idade)))


def eventos_de_efeito(proj, rel, modelo='principal', original=False):
    """Variantes do grafo que tocam o .anm `rel`: [dict(clipe, tick, eventos)]. Evento: (chave do efeito, osso, quadro, fim marcado ou None, herdado do pai); chave e osso em hash."""
    if 'bin_anim' not in proj.cfg['modelo'][modelo]:
        return []
    r, pais = [], grafo.eventos_dos_pais(proj, modelo, original)
    for k, c, anm in grafo.clipes(proj, modelo, original):
        if anm == rel:
            ev = [(e, h) for h, L in ((False, valor(c, 'mEventDataMap')), (True, pais.get(k))) for _, e in L or [] if e.classe == H('ParticleEventData')]
            r.append(dict(clipe=k, tick=valor(c, 'mTickDuration'), eventos=[
                (valor(e, 'mEffectKey'), valor(par, 'mBoneName') if par is not None else None, float(valor(e, 'mStartFrame') or 0), valor(e, 'mEndFrame'), h)
                for e, h in ev for par in valor(e, 'mParticleEventDataPairList') or [None]]))
    return r


def sempre_ligados(proj, modelo='principal', original=False):
    """[(chave, osso)] dos efeitos que a ficha da skin deixa ligados o tempo todo (`idleParticlesEffects`). Clipe nenhum os dispara: a cena do parado saía vazia, e quem edita concluía que a skin não tinha efeito contínuo."""
    f = (proj.orig if original else proj.novo)(proj.rel(modelo, 'bin')) if 'bin' in proj.cfg['modelo'][modelo] else None
    if f is None or not f.is_file():
        return []
    return [(valor(x, 'effectKey'), H(valor(x, 'boneName') or '')) for e in fm.ler_bin(f).entradas for x in valor(e, 'idleParticlesEffects') or []]


def disparos(proj, P, v, mais=(), modelo='principal', original=False):
    """O que se vê no clipe do Palco P: [dict(efeito, osso, quadro, voo, fonte 'grafo', 'manual' ou 'sempre', ...)] e [o que não dá para desenhar, com o motivo]."""
    E = P.m.E
    raiz = min((i for i in range(len(E)) if E.pai[i] < 0), key=lambda i: float(np.linalg.norm(E.bind[i, :3, 3])))
    r, fora, ossos = {}, [], {H(n): n for n in E.nomes} | dict.fromkeys((None, 0), E.nomes[raiz])      # evento sem osso nasce na origem do personagem: um em cada cinco do Zed 13 original é assim
    for x in eventos_de_efeito(proj, P.rel, modelo, original):
        for chave, osso, q0, fim, herdado in x['eventos']:
            if not chave:                                              # evento vazio, que a Riot também deixa no arquivo: não solta nada
                continue
            s, n = v.filhos.get(chave), ossos.get(osso)
            s = v.filhos.get(s, s)
            if s not in v.S or not n:
                fora.append(f'evento do grafo no quadro {q0:g}: ' + (f'o osso {osso or 0:08x} de {s} não existe no esqueleto' if s in v.S else f'a chave {chave or 0:08x} não leva a nenhum efeito lido'))
                continue
            d = r.setdefault((s, n, q0), dict(efeito=s, osso=n, quadro=q0, voo=None, fonte='grafo', chave=chave, variantes={}, fim_marcado=fim))
            d['variantes'][x['clipe']] = herdado
    r = list(r.values())
    for chave, osso in sempre_ligados(proj, modelo, original):
        s = v.filhos.get(chave)
        s = v.filhos.get(s, s)
        if v.S.get(s) and osso in ossos:                                # nasceu bem antes do quadro 0: já está no regime dele
            r.append(dict(efeito=s, osso=ossos[osso], quadro=-4. * P.fps, voo=None, fonte='sempre', chave=chave, variantes={}, fim_marcado=None))
        else:
            fora.append('efeito sempre ligado: ' + (f'o osso {osso or 0:08x} de {s} não existe no esqueleto' if v.S.get(s) else f'a chave {chave or 0:08x} não leva a nenhum efeito lido'))
    for x in mais or []:                                               # Q_Mis@7.5:osso:rapidez:altura:frente
        n, _, resto = x.partition('@')
        c = [k for k in v.S if n and k.lower().endswith(n.lower())]
        c = [k for k in c if k.lower() == n.lower()] or c              # nome inteiro não é ambíguo
        try:
            q0, osso, *voo = resto.split(':')
            if len(voo) > 3:
                raise ValueError
            q0, voo, osso = float(q0), [float(y) for y in voo] or None, ossos.get(H(osso))
        except ValueError:
            fora.append(f'{x}: use efeito@quadro:osso[:rapidez[:altura[:frente]]]')
            continue
        if c and osso and np.isfinite([q0, *(voo or [])]).all():
            r.append(dict(efeito=c[0], osso=osso, quadro=q0, voo=voo, fonte='manual', candidatos=c))
        else:
            fora.append(f'{x}: ' + ('efeito não encontrado' if not c else 'osso não encontrado' if not osso else 'número inválido'))
    return r, list(dict.fromkeys(fora))


def soltar(P, v, x, q, img, px, larg, centro):
    """Pinta em `img` um disparo como está no quadro q. Antes, `P.desenhar` no mesmo quadro e a profundidade dele em `v.fundura`."""
    t, centro, v.corpo = (q - x['quadro']) / P.fps, np.array(centro, float), P.pele       # textura presa ao corpo acompanha a pose do clipe
    if t < 0:
        return img
    if x['voo']:
        rapidez, alto, frente = [*x['voo'], 0., 0.][:3]
        lugar = _projetil(P.osso(x['osso'], x['quadro'])[1] * [1, 0, 1] + [0, alto, frente], np.eye(3), rapidez)(t)
    else:
        def lugar(idade, preso):
            return P.osso(x['osso'], q if preso else q - idade * P.fps)     # o efeito herda o GIRO do osso, não só o lugar: o c_buffbone_glb_layout_loc vem virado 180 graus (ver base/VFX.md)
    return v.quadro(x['efeito'], t, px, larg, centro=centro, img=img, voa=False, lugar=lugar)


def _cena(proj, original, a):
    """Tira de um clipe com os efeitos que o grafo dele dispara e os que `--mais` pede."""
    clipe, _, qs = a.clipe.partition(':')
    qs = [float(x) for x in qs.split(',')] if qs else list(range(0, 13, 2))
    P, v = Palco(proj, clipe, original, a.modelo), Previa(proj, original)
    toca, fora = disparos(proj, P, v, a.mais, a.modelo, original)
    if fora:
        print('fora da cena: ' + '; '.join(fora))
    tira = []
    for q in qs:
        img, v.fundura = P.desenhar(q, a.px, a.largura, a.centro)
        for x in toca:
            soltar(P, v, x, q, img, a.px, a.largura, a.centro)
        tira.append(img)
    return qs, tira, [f"{x['efeito']}@{x['quadro']:g}:{x['osso']}" if x['fonte'] != 'sempre' else f"{x['efeito']} sempre ligado em {x['osso']}" for x in toca]


def cena(proj, a):
    """Corpo, efeitos do grafo e projétil juntos: é onde se vê se o míssil sai da mão ou do meio do corpo."""
    lados = [True, False] if a.contra else [a.original]
    R = [_cena(proj, o, a) for o in lados]
    H0, L = a.px + 14, []
    for o, (qs, tira, toca) in zip(lados, R):
        print('original:' if o else 'novo:', ', '.join(toca) or 'nenhum efeito no clipe')
        L.append([])
        for q, x in zip(qs, tira):
            im = Image.new('RGB', (a.px, H0))
            im.paste(Image.fromarray(np.uint8(np.clip(x, 0, 1) * 255)), (0, 14))
            ImageDraw.Draw(im).text((3, 1), f'{"original" if o else "novo"} q{q:g}', fill='white')
            L[-1].append(im)
    linhas = zip(*(folhas.fatias(x, min(a.colunas, folhas.colunas(a.px))) for x in L))        # cada quadro novo logo abaixo do mesmo quadro do original
    folhas.gravar(a.saida or proj.trabalho / 'previas' / 'cena.png', [folhas.pilha([folhas.tira(y) for y in x]) for x in linhas])


def _leitura(tira, px):
    """Quanto o efeito se destaca do chão: soma do contraste (qualquer cor) por quadro; e o pico de luz."""
    q = tira.reshape(px, -1, px, 3).transpose(1, 0, 2, 3)
    d = np.abs(q - np.array(CHAO)).max(-1)
    return float(np.sort(np.where(d > .09, d, 0).sum((1, 2)))[-2:].mean()) / px ** 2 * 100, float(np.quantile(q.max(-1), .9995))


def _linha(proj, nome, orig, n, px, larg):
    """Tira de n instantes de um efeito."""
    v = Previa(proj, orig)
    s = next((k for k in v.S if k.lower().endswith(nome.lower())), None)
    if s is None:                                                      # efeito novo, que a Riot não tem: chão vazio no lugar do original
        return nome, [0.] * n, np.full((px, px * n, 3), CHAO, float), []
    f = [iv.emissor(e) for e in v.S[s]]
    fim = min(max([x['fim'] for x in f if not x['laco']] or [1.5]), 3.)
    larg = larg or float(np.clip(2.6 * max([x['tamanho'] for x in f if not x['malha']] or [250]), 350, 1300))
    ts = fim * np.linspace(.04, .85, n) ** 1.35                        # mais quadros no estouro, que é onde se lê
    return s, ts, np.concatenate([v.quadro(s, t, px, larg) for t in ts], 1), sorted({b for a, b in v.fora if a == s})


def vfx(proj, a):
    from .projeto import paralelo
    if a.regua:
        from . import regua, regua_vfx
        regua.refazer('impacto', regua_vfx._padrao)
        a.medir = True
    B = Previa(proj)
    nomes = [k for f in a.efeitos or ['BA_tar', 'Q_tar', 'E_cas', 'W_tar', 'R_Tar_pop_Kill'] for k in B.S if f.lower() in k.lower()]
    if not nomes:
        raise SystemExit(f'nenhum efeito com esse nome no projeto. Há {len(B.S)}: {", ".join(sorted(B.S)[:40]) or "nenhum"}\n'
                         'Projeto antigo não tem os das habilidades, que moram em BINs ligados ao da skin: `./f extrair NOME` traz todos')
    if a.medir:
        from . import regua_vfx
        return regua_vfx.contra_a_riot(proj, B, nomes)
    R = list(paralelo([(_linha, proj, s, o, a.quadros, a.px, a.largura) for s in nomes for o in (True, False)], 4))
    L = []
    print(f'{"efeito":34s}{"leitura":>16s}{"pico de luz":>16s}      (original -> novo; leitura abaixo de 70 % = o inimigo enxerga pior)')
    fracos = []
    for i in range(0, len(R), 2):
        (l0, p0), (l1, p1) = _leitura(R[i][2], a.px), _leitura(R[i + 1][2], a.px)
        ruim = l0 > .05 and l1 < .7 * l0
        fracos += [R[i][0]] * ruim
        print(f'{R[i][0]:34s}{l0:7.2f} ->{l1:6.2f} {p0:7.2f} ->{p1:6.2f}{"   FRACO" if ruim else "   maior que o original" if l1 > 1.8 * l0 + .3 else ""}')
    for i, (s, ts, x, fora) in enumerate(R):
        im = Image.new('RGB', (a.quadros * a.px, a.px + 14))
        im.paste(Image.fromarray(np.uint8(x * 255)), (0, 14))
        ImageDraw.Draw(im).text((3, 1), f'{s} {"NOVO" if i % 2 else "original"}   ' + ' '.join(f'{t:.2f}s' for t in ts), fill='white')
        L.append(im)
        if i % 2 and fora:
            print(f'{s}: fora da prévia: {", ".join(fora)}')
    folhas.gravar(a.saida or proj.trabalho / 'previas' / 'vfx.png', [folhas.pilha(x) for x in folhas.fatias(L, 2)])
    if a.exigir and fracos:
        raise SystemExit('efeitos menos legíveis que os da Riot: ' + ', '.join(fracos))
