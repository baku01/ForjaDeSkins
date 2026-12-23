"""Tecido, cabelo, língua e tentáculo: cadeias simuladas em Rust que viram ossos do ANM.

O jogo NÃO simula nada: ele toca o que está gravado. Aqui o movimento é calculado uma vez,
fora do jogo, e gravado osso a osso. Leia `.agents/skills/animar-tentaculo-pano-asa-cabelo/SKILL.md` antes de ajustar.
"""
from dataclasses import dataclass, field
import numpy as np
from . import formatos as fm
from .esqueleto import giro_entre, mover, orto, rot, suavizar, unit


@dataclass
class Material:
    """Valores em 1/s² (mola) e 1/s (freio), interpolados da raiz à ponta da cadeia."""
    mola: tuple = (90, 18)       # quanto a peça obedece à pose; ponta menor = mais atraso
    freio: tuple = (11, 4)       # menor = balança mais vezes antes de parar
    peso: float = 5.5            # gravidade residual (a pose já tem gravidade; 9.8 pesa em dobro)
    elasticidade: float = .03    # folga do comprimento; seda 0.02, borracha 0.10
    vento: float = 0.            # m/s² na ponta
    limite: float = 80.          # graus que um segmento pode se afastar da pose; perto de 180 o osso pisca
    giro: float = .85            # quanto acompanha o giro do corpo (0 = varre o rosto num giro)


SEDA = Material((70, 22), (8, 4.5), 5.5, .03, .6)
COURO = Material((160, 70), (16, 10), 7, .01, .1)
CABELO = Material((95, 17), (13, 4.8), 0., .03, .5)
ARMADURA = Material((400, 260), (34, 26), 3, .005, 0.)
VISCOSO = Material((60, 14), (8, 3.4), 0., .10, .9)


@dataclass
class Cadeia:
    """Ossos em ordem raiz -> ponta. `ponta`: posição no bind do fim do último osso."""
    ossos: list
    ponta: np.ndarray
    material: Material = field(default_factory=lambda: SEDA)
    raio: tuple = (.02, .01)


def simular(E, W, cadeias, corpo, capsulas=(), ciclo=False, fps=30., passos=4, onda=None, pontas=(True, True)):
    """Devolve W com as cadeias simuladas.

    E: esqueleto; W: globais internas (n, J, 4, 4) já com a pose-alvo; corpo: osso cujo giro
    arrasta tudo; capsulas: [(osso_a, osso_b, raio)]; onda(cadeia, ponto, t 0..1) -> xyz soma
    um movimento próprio (respiração, ondulação de tentáculo) à pose-alvo. `pontas`: esse movimento
    nasce/morre no começo e no fim do clipe (False = já começa ou termina valendo, ex.: tentáculo fincado).
    """
    n, W = len(W), W.copy()
    P, faixa, mola, freio, raio, vento = [], [], [], [], [], []
    t = np.arange(n) / max(1, n - 1)
    for ic, c in enumerate(cadeias):
        o = c.ossos
        fim = (W[:, o[-1]] @ E.inv[o[-1]] @ np.r_[c.ponta, 1])[:, :3]
        x = np.concatenate([W[:, o][..., :3, 3], fim[:, None]], 1)
        k = x.shape[1]
        s = np.linspace(0, 1, k)
        if onda is not None:
            q = np.minimum(np.arange(n) if pontas[0] else n, n - 1 - np.arange(n) if pontas[1] else n)
            env = np.ones(n) if ciclo else np.sin(np.pi / 2 * np.clip(q / 6, 0, 1)) ** 2
            for j in range(1, k):
                x[:, j] += onda(ic, s[j], t) * env[:, None]
        faixa.append((sum(q.shape[1] for q in P), sum(q.shape[1] for q in P) + k))
        P.append(x)
        m = c.material
        mola += list(np.interp(s, [0, 1], m.mola))
        freio += list(np.interp(s, [0, 1], m.freio))
        raio += list(np.interp(s, [0, 1], c.raio))
        fase = 2 * np.pi * max(1, round((n - 1) / 40)) * t[:, None] - 3 * s[None] + 2.1 * ic
        amp = m.vento * s[None] ** 1.5
        vento.append(np.stack([amp * np.sin(fase), .6 * amp * np.sin(fase + 1.2), .4 * amp * np.sin(2 * fase)], -1)
                     - np.array([0, 0, m.peso]) * (s[None, :, None] > 0))
    alvo, vento = np.concatenate(P, 1), np.concatenate(vento, 1)
    caps = np.stack([np.concatenate([W[:, a, :3, 3], W[:, b, :3, 3]], -1) for a, b, _ in capsulas], 1) if capsulas else np.zeros((n, 0, 6))
    R = orto(W[:, corpo])
    guin = np.unwrap(np.arctan2(R[:, 1, 0] - R[:, 0, 1], R[:, 0, 0] + R[:, 1, 1]))
    eixo = np.c_[W[:, corpo, :3, 3], guin]
    b = lambda a: np.ascontiguousarray(a, '<f4').tobytes()
    q = fm.nu.simular(b(alvo), alvo.shape[1], faixa, mola, freio, raio, b(caps), [c[2] for c in capsulas], b(eixo), b(vento), fps, passos,
                      (0., 0., 0.), max(c.material.elasticidade for c in cadeias), bool(ciclo), 45, float(np.mean([c.material.giro for c in cadeias])))
    s = np.frombuffer(q, '<f4').reshape(alvo.shape).astype(float).copy()
    s = suavizar(s, .7, ciclo)
    for c, (i, f) in zip(cadeias, faixa):
        s[:, i:f] += alvo[:, i:i + 1] - s[:, i:i + 1]         # a raiz é do corpo: suavizada, ela descolava e a malha estalava em quadro rápido
        lim, q = np.radians(c.material.limite), s[:, i:f].copy()
        for j in range(f - i - 1):                      # junta: a dobra satura suave em `limite`, a ponta segue
            a, v = unit(alvo[:, i + j + 1] - alvo[:, i + j]), s[:, i + j + 1] - s[:, i + j]
            L = np.linalg.norm(v, axis=1, keepdims=True)
            v = v / np.maximum(L, 1e-9)
            fim = E.bind[c.ossos[j + 1], :3, 3] if j + 1 < len(c.ossos) else c.ponta
            x = L / max(1e-6, np.linalg.norm(fim - E.bind[c.ossos[j], :3, 3]))         # alvo longe demais esticava um segmento só a 220 %
            L = np.where(x > 1.25, (1.25 + .35 * np.tanh((x - 1.25) / .35)) / np.maximum(x, 1e-6), 1) * L
            ang = np.arccos(np.clip((a * v).sum(1), -1, 1))
            lado = v - a * (a * v).sum(1, keepdims=True)
            m = np.linalg.norm(lado, axis=1, keepdims=True)
            lado = lado / np.maximum(m, 1e-6) * np.clip(m / .15, 0, 1)      # sem lado definido (~180) volta à pose
            novo = lim * np.tanh(ang / lim)
            q[:, j + 1] = q[:, j] + unit(a * np.cos(novo)[:, None] + lado * np.sin(novo)[:, None]) * L
        q = suavizar(q, .6, ciclo)
        s[:, i:f] = q + alvo[:, i:i + 1] - q[:, :1]
        for j, o in enumerate(c.ossos):
            G = giro_entre(alvo[:, i + j + 1] - alvo[:, i + j], s[:, i + j + 1] - s[:, i + j])
            W[:, o, :3, :3] = G @ W[:, o, :3, :3]
            W[:, o, :3, 3] = s[:, i + j]
    return W


def viver(E, W, cadeias, ciclo=True, forca=1., semente=0, voltas=None, sempre=False):
    """Vida própria de tentáculo, cauda ou antena: move por CURVATURA, não por deslocamento. Use antes de `simular`.

    Cada vértebra dobra um pouco e a dobra soma na seguinte, então o comprimento se conserva e a ponta
    enrola e desenrola como a de um polvo. Três camadas, todas com voltas inteiras (o ciclo fecha):
      onda     dobra que caminha da raiz à ponta em dois eixos (serpenteia em espiral, não num plano)
      enrolar  a ponta fecha em caracol e reabre, em tempo diferente em cada tentáculo
      procurar a base varre devagar, como quem fareja
    Num clipe que não é ciclo o movimento nasce e morre nas pontas do clipe. Com `sempre` ele nunca para:
    como as voltas são inteiras, todo clipe começa e termina na MESMA fase, e a emenda entre clipes não salta
    (use a mesma `forca` e `semente` em todos).
    """
    n, W = len(W), W.copy()
    t = np.arange(n) / max(1, n - 1)
    v = voltas or max(1, round(n / 55))
    env = np.ones(n) if ciclo or sempre else np.sin(np.pi / 2 * np.clip(np.minimum(np.arange(n), n - 1 - np.arange(n)) / 8, 0, 1)) ** 2
    for ic, c in enumerate(cadeias):
        g = np.random.default_rng(semente * 100 + ic)
        fi, m = g.uniform(0, 2 * np.pi, 5), v + (ic % 2 if n > 70 else 0)
        sentido = 1 if ic % 2 else -1
        k = len(c.ossos)
        # eixos de dobra da cadeia no repouso
        d = unit(c.ponta - E.bind[c.ossos[0], :3, 3])
        a = unit(np.cross(d, (0, 0, 1.)))
        b = np.cross(d, a)
        for j, o in enumerate(c.ossos):
            s = (j + 1) / k
            f = 2 * np.pi * m * t - 3.4 * s
            fecha = .5 + .5 * np.sin(2 * np.pi * max(1, m // 2) * t + fi[2])
            ga = forca * env * (13 * s ** .6 * np.sin(f + fi[0]) + 5 * s * np.sin(2 * f + fi[1]) + 25 * s ** 2.2 * fecha ** 1.6 * sentido)
            gb = forca * env * (11 * s ** .6 * np.cos(f + fi[0]) + 4 * s * np.sin(2 * f + fi[3]) + (9 * np.sin(2 * np.pi * max(1, m // 2) * t + fi[4]) if j == 0 else 0))
            R = orto(W[:, o] @ E.inv[o])
            for eixo, gr in ((a, ga), (b, gb)):
                x = R @ eixo
                G = np.stack([rot(e, q) for e, q in zip(x, gr)])
                M = np.tile(np.eye(4), (n, 1, 1))
                p = W[:, o, :3, 3]
                M[:, :3, :3], M[:, :3, 3] = G, p - np.einsum('nij,nj->ni', G, p)
                for i in c.ossos[j:]:
                    W[:, i] = M @ W[:, i]
    return W


def criar_cadeia(E, pai, curva, prefixo):
    """Ossos novos ao longo de uma curva: [(nome, pai, global interna)], para `acrescentar_ossos`.

    O último ponto da curva é a ponta e não vira osso. O eixo Z do osso aponta para o próximo.
    """
    curva, r = np.asarray(curva, float), []
    base = len(E)
    for i in range(len(curva) - 1):
        z = unit(curva[i + 1] - curva[i])
        M = mover(curva[i])
        M[:3, :3] = giro_entre(np.array([0, 0, 1.]), z)
        r.append((f'{prefixo}_{i + 1}', pai if i == 0 else base + i - 1, M))
    return r


def tranco(P):
    """Aceleração (p99, m/quadro²) de pontos (n, k, 3): mede tremor. Compare com o original."""
    a = np.linalg.norm(np.diff(P, 2, axis=0), axis=-1)
    return float(np.percentile(a, 99)) if len(P) > 2 else 0.


# ---------------------------------------------------------------- pano em anéis: saia, capa, manga, barra

def criar_aneis(E, pai, aneis, prefixo):
    """Ossos para um pano. `aneis` (A, N, 3) no repouso: linha 0 = onde o pano é costurado (cintura, gola), sem osso.

    -> ([(nome, pai, global interna)], ids (A-1, N)). Cada coluna é uma cadeia de cima para baixo.
    """
    A, N = aneis.shape[:2]
    ids = len(E) + np.arange((A - 1) * N).reshape(N, A - 1).T
    r = [(f'{prefixo}_{c + 1:02d}_{a}', pai if a == 1 else int(ids[a - 2, c]), mover(aneis[a, c])) for c in range(N) for a in range(1, A)]
    return r, ids


def malha_aneis(aneis, ids, pai, por_anel=5, por_coluna=4, fecha=True):
    """Pano liso entre os anéis, já com UV (u = volta, v = queda) e pesos bilineares. -> p, f, uv, b, w

    Pesos bilineares são o segredo: cada vértice obedece a 2 colunas e 2 alturas, então nem a volta nem a
    queda têm degrau. Dê espessura com `malha.lamina` ou duplique com normal invertida: o jogo esconde o verso.
    """
    from .malha import grade
    A, N = aneis.shape[:2]
    s = np.linspace(0, A - 1, (A - 1) * por_anel + 1)
    t = np.linspace(0, N if fecha else N - 1, (N if fecha else N - 1) * por_coluna + 1)
    S, T = (x.ravel() for x in np.meshgrid(s, t, indexing='ij'))

    def cr(P, x, volta):                                # Catmull-Rom num eixo: a curva passa pelos anéis sem quina
        n = len(P)
        i = np.minimum(np.floor(x).astype(int), n - 1 if volta else n - 2)
        q = (lambda k: P[k % n]) if volta else (lambda k: P[np.clip(k, 0, n - 1)])
        u = (x - i)[:, None, None]
        a, b, c, d = q(i - 1), q(i), q(i + 1), q(i + 2)
        return .5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u ** 2 + (3 * b - a - 3 * c + d) * u ** 3)
    g = cr(np.swapaxes(aneis, 0, 1), t, fecha)          # (len t, A, 3)
    p = cr(np.swapaxes(g, 0, 1), s, False).reshape(-1, 3)
    todos = np.concatenate([np.full((1, N), pai), ids])
    a0, c0 = np.minimum(S.astype(int), A - 2), np.floor(T).astype(int)
    if not fecha:
        c0 = np.minimum(c0, N - 2)
    ka, kc = S - a0, T - c0
    ka, kc = ka * ka * (3 - 2 * ka), kc * kc * (3 - 2 * kc)
    b = np.stack([todos[a0, c0 % N], todos[a0, (c0 + 1) % N], todos[a0 + 1, c0 % N], todos[a0 + 1, (c0 + 1) % N]], -1)
    w = np.stack([(1 - ka) * (1 - kc), (1 - ka) * kc, ka * (1 - kc), ka * kc], -1)
    return p, grade(len(s), len(t)), np.stack([T / T.max(), S / S.max()], -1), b, w


def _fora(p, a, b, r):
    """Tira pontos de dentro de uma cápsula (perna, braço, tronco)."""
    ab = b - a
    q = a + np.clip(((p - a) @ ab) / max(1e-9, ab @ ab), 0, 1)[:, None] * ab
    d = p - q
    l = np.linalg.norm(d, axis=1, keepdims=True)
    return np.where(l < r, q + d / np.maximum(l, 1e-6) * r, p)


def simular_aneis(E, W, ids, aneis, pai, capsulas=(), material=None, ciclo=False, pernas=None, ar=(0, .5, 0), ondas=.65,
                  chao=None, fecha=True, fps=30., passos=4):
    """Pano com peso, ar e colisão. Devolve W com os ossos dos anéis simulados.

    pernas: (osso_esq, osso_dir, k) faz a pose-alvo seguir as pernas (k = quanto, por anel; ex. (.34, .46)).
            Sem isso o pano só reage DEPOIS de a coxa bater nele.
    ar: aceleração constante em m/s² no referencial interno (frente é -Y: corrida empurra para +Y).
    ondas: ondulação que corre pela barra, com voltas inteiras no ciclo. chao: altura mínima da barra.
    O que segura o pano: queda quase inextensível (.96 a 1.03), volta frouxa (.72 a 1.22), que é o que permite prega.
    """
    m = material or Material((70, 24), (7., 3.6), 5.5, .03, .6)
    n, (A, N) = len(W), aneis.shape[:2]
    W, h = W.copy(), 1 / fps / passos
    Gp, hom = W[:, pai] @ E.inv[pai], np.concatenate([aneis, np.ones((A, N, 1))], -1)
    alvo = np.einsum('nij,akj->naki', Gp, hom)[..., :3]
    if pernas:
        L, R, k = pernas
        x = aneis[1:, :, 0]
        lado = np.clip(.5 + .9 * x / np.abs(x).max(), 0, 1)[None, ..., None]
        k = np.asarray(k, float)[None, :, None, None]
        pl, pr = (np.einsum('nij,akj->naki', W[:, o] @ E.inv[o], hom[1:])[..., :3] for o in (L, R))
        alvo[:, 1:] = alvo[:, 1:] * (1 - k) + k * (pl * lado + pr * (1 - lado))
    queda = np.linalg.norm(np.diff(aneis, axis=0), axis=-1)[..., None]
    volta = np.linalg.norm(np.roll(aneis, -1, 1) - aneis, axis=-1)[..., None]
    if not fecha:
        volta[:, -1] = np.inf
    s = np.linspace(0, 1, A)[:, None, None]
    mola, freio = (np.interp(s, [0, 1], q) for q in (m.mola, m.freio))
    seq, ini = (np.r_[np.tile(np.arange(n - 1), 3), 0], 2 * (n - 1)) if ciclo and n > 2 else (np.r_[np.zeros(45, int), np.arange(n)], 45)
    P, V, saida = alvo[seq[0]].copy(), np.zeros((A, N, 3)), np.zeros((n, A, N, 3))
    set_, v = np.arange(N) * 2 * np.pi / N, max(1, round((n - 1) / 40))
    Rp, desce = orto(Gp), np.array([0, 0, -1.])
    ant = seq[0]
    for it, q in enumerate(seq):
        for sb in range(passos):
            u = (sb + 1) / passos
            meio = lambda a: a[ant] * (1 - u) + a[q] * u
            a_, t = meio(alvo), 2 * np.pi * ((it + u) % max(1, n - 1)) / max(1, n - 1)
            on = (np.sin(2 * v * t + 1.7 * set_) + .5 * np.sin(3 * v * t - 2 * set_))[None, :, None]
            raio = unit((a_ - a_.mean(1, keepdims=True)) * [1, 1, 0])
            # a pose-alvo já tem a gravidade do repouso: só entra a DIFERENÇA quando o corpo inclina
            f = m.peso * (desce - Rp[q] @ desce) + np.asarray(ar, float) * (1 + .45 * on) + ondas * on * raio * (.4 + s)
            V += h * (mola * (a_ - P) - freio * V + f)
            velho = P.copy()
            P = P + h * V
            P[0] = a_[0]
            caps = [(meio(W[:, i, :3, 3]), meio(W[:, j, :3, 3]), r) for i, j, r in capsulas]
            for _ in range(4):
                for a in range(1, A):
                    d = P[a] - P[a - 1]
                    l = np.linalg.norm(d, axis=1, keepdims=True)
                    P[a] = P[a - 1] + d * np.clip(l, queda[a - 1] * .96, queda[a - 1] * (1 + m.elasticidade)) / np.maximum(l, 1e-6)
                    e = np.roll(P[a], -1, 0) - P[a]
                    l = np.linalg.norm(e, axis=1, keepdims=True)
                    ok = np.isfinite(volta[a])
                    alvo_l = np.where(ok, np.clip(l, np.where(ok, volta[a], 0) * .72, np.where(ok, volta[a], 1) * 1.22), l)
                    c = .35 * (1 - alvo_l / np.maximum(l, 1e-6)) * e
                    P[a] += c - np.roll(c, 1, 0)
                for x, y, r in caps:
                    for a in range(1, A):
                        P[a] = _fora(P[a], x, y, r)
                        # meio da aresta também colide: sem isto o joelho passa ENTRE duas colunas
                        md = .5 * (P[a] + np.roll(P[a], -1, 0))
                        dd = .6 * (_fora(md, x, y, r * .92) - md)
                        dd[~np.isfinite(volta[a, :, 0])] = 0
                        P[a] += dd + np.roll(dd, 1, 0)
                        md = .5 * (P[a] + P[a - 1])
                        P[a] += _fora(md, x, y, r) - md
                if chao is not None:
                    P[1:, :, 2] = np.maximum(P[1:, :, 2], chao)
            V = np.clip((P - velho) / h, -5, 5)
        ant = q
        if it >= ini:
            saida[it - ini] = P
    if ciclo and n > 2:
        saida[-1] = saida[0]
    saida = suavizar(saida, .8, ciclo)

    def quadro(X, a):
        """Referencial de cada ponto do pano: tangente da volta, normal, descida."""
        d = X[..., a, :, :] - X[..., a - 1, :, :]
        if a + 1 < A:
            d = d + .6 * (X[..., a + 1, :, :] - X[..., a, :, :])
        d = unit(d)
        g = np.roll(X[..., a, :, :], -1, -2) - np.roll(X[..., a, :, :], 1, -2)
        if not fecha:
            g[..., 0, :], g[..., -1, :] = X[..., a, 1, :] - X[..., a, 0, :], X[..., a, -1, :] - X[..., a, -2, :]
        g = unit(g - d * (g * d).sum(-1, keepdims=True))
        return np.stack([g, np.cross(d, g), d], -1)
    for a in range(1, A):
        R = quadro(saida, a) @ np.swapaxes(quadro(aneis, a), -1, -2)
        for c in range(N):
            o = ids[a - 1, c]
            W[:, o, :3, :3] = R[:, c] @ E.bind[o][:3, :3]
            W[:, o, :3, 3] = saida[:, a, c]
    return W


def bater(n, batidas=1, abre=10., amplitude=14., atraso=0., ciclo=True):
    """Graus de abertura de um segmento de asa por quadro. Cada segmento mais longe usa `atraso` maior (.13, .30).

    Bate mais rápido para baixo do que sobe (2º harmônico). `batidas` inteiras fecham o ciclo.
    """
    t = np.arange(n) / max(1, n - 1)
    f = 2 * np.pi * (max(1, round(batidas)) * t - atraso)
    env = 1. if ciclo else np.sin(np.pi / 2 * np.clip(np.minimum(np.arange(n), n - 1 - np.arange(n)) / 6, 0, 1)) ** 2
    return abre + amplitude * env * (np.sin(f) + .22 * np.sin(2 * f + .6))


def chicotear(E, W, cadeia, arma, bate, solta, volta, graus=30., atraso=3., passa=.38):
    """Golpe de tentáculo por CURVATURA: enrola a ponta para cima enquanto arma, desenrola da raiz para a ponta ao bater,
    passa do ponto, assenta, e na volta recolhe enrolando de leve. Use antes de `simular`; quem leva a ponta ao alvo é `onda`.

    arma/bate/solta/volta: quadros. graus: dobra da última junta. atraso: quadros entre a raiz e a ponta (é isso que lê como chicote).
    """
    n, W, k = len(W), W.copy(), len(cadeia.ossos)
    d = unit(cadeia.ponta - E.bind[cadeia.ossos[0], :3, 3])
    a = unit(np.cross(d, (0, 0, 1.)))
    t = np.arange(n, dtype=float)
    # a ponta fecha no quadro da batida: quem se adianta é a raiz
    x = [0, arma, bate, bate + 2.5, bate + 6, solta + 1, (solta + volta) / 2 + 1, volta]
    y = [0, 1, 0, -passa, 0, 0, .45, 0]
    x = np.maximum.accumulate(np.array(x, float) + np.arange(len(x)) * 1e-3)
    for j, o in enumerate(cadeia.ossos):
        s = (j + 1) / k
        g = suavizar(np.interp(t + atraso * (1 - s), x, y), .8)
        g = graus * s ** 1.4 * g * np.clip(t / 3, 0, 1) * np.clip((n - 1 - t) / 4, 0, 1)
        eixo = orto(W[:, o] @ E.inv[o]) @ a
        G = np.stack([rot(e, q) for e, q in zip(eixo, g)])
        M = np.tile(np.eye(4), (n, 1, 1))
        r = W[:, o, :3, 3]
        M[:, :3, :3], M[:, :3, 3] = G, r - np.einsum('nij,nj->ni', G, r)
        for i in cadeia.ossos[j:]:
            W[:, i] = M @ W[:, i]
    return W


def _no_tempo(a, q, ciclo):
    """`a` (n, ...) lido nos quadros fracionários `q` (n,): dá a volta no ciclo, segura as pontas fora dele."""
    n = len(a)
    q = q % (n - 1) if ciclo and n > 1 else np.clip(q, 0, n - 1)
    i = np.minimum(q.astype(int), max(0, n - 2))
    u = (q - i).reshape((-1,) + (1,) * (a.ndim - 1))
    return a[i] * (1 - u) + a[np.minimum(i + 1, n - 1)] * u


def _corta(l, r, dobra):
    """Direções l (n,3) a no máximo `dobra` graus de r."""
    ang = np.degrees(np.arccos(np.clip(l @ r, -1, 1)))
    eixo = np.cross(np.broadcast_to(r, l.shape), l)
    reto = np.linalg.norm(eixo, axis=1) < 1e-6
    eixo[reto] = np.cross(r, (1., 0, 0) if abs(r[0]) < .9 else (0, 1., 0))
    return np.where((ang > dobra)[:, None], np.einsum('nij,j->ni', rot(unit(eixo), np.minimum(ang, dobra)), r), l)


def _junta_viva(l, r, dobra, passo, ciclo=False):
    """Direções locais l (n,3) de uma junta cujo repouso é r: dobra no máximo `dobra` graus e muda no máximo `passo` por quadro."""
    l, n = _corta(l, r, dobra), len(l)
    for _ in range(60):                             # espalha o excesso pelos vizinhos: os quadros calmos não mudam
        ang = np.degrees(np.arccos(np.clip((l[1:] * l[:-1]).sum(1), -1, 1)))
        ruim = ang > passo
        if not ruim.any():
            break
        m = np.zeros(n)
        m[1:] = np.maximum(m[1:], ruim)
        m[:-1] = np.maximum(m[:-1], ruim)
        viz = (np.vstack([l[-2:-1] if ciclo else l[:1], l[:-1]]) + np.vstack([l[1:], l[1:2] if ciclo else l[-1:]])) / 2
        l = _corta(unit(l + .5 * m[:, None] * (viz - l)), r, dobra)
        if ciclo:
            l[-1] = l[0]
    return l


def _onda_propria(j, i, f, f0, fl, fi, amplitude, enrola, calma, sentido):
    """A onda de quem vive sozinho (sem `corpo`): serpenteia em espiral."""
    return (amplitude[i] * calma * (np.sin(f + fi[0]) + .28 * np.sin(2 * f + fi[1])), sentido * .8 * amplitude[i] * calma * (np.cos(f + fi[0]) + .25 * np.sin(2 * f + fi[2])),
            enrola[i] * calma * (.5 + .5 * np.sin(f0 - fl * 1.3 * j + fi[3])) ** 1.6, np.sin(f0 - .5 * j + fi[4]))


def mando_do_corpo(R, p, lados, fps=30., ciclo=False, rumo=None, carrega=(1., 1.35), chega=(50, 260), lento=7., vontade=.4, comprimento=2.):
    """O que o corpo manda para as cadeias presas nele, para `serpentear(corpo=...)`.

    R (n,3,3): giro do peito desde o repouso; p (n,3): onde ele está; rumo: graus para onde o clipe está virado; lados: +1 ou -1 por cadeia (espelha).
    carrega, chega: quanto do giro do peito a raiz e a ponta levam, e quantos ms depois. Medido em caudas, asas, tentáculos e cabelos longos da Riot.
    lento: quadros da média que separa a POSTURA (quem chama decide quanto segue) do MOVIMENTO (esse a cadeia leva inteiro).
    vontade: parte do balanço que é da própria cadeia. Na Riot o giro do peito explica só parte do que o apêndice faz: o resto é atuação dele.
    -> dict; ['postura'] é o R lento, no rumo do clipe."""
    from .atuacao import deriva
    n = len(R)
    Z = rot((0, 0, 1), np.zeros(n) if rumo is None else rumo)
    S = orto(np.swapaxes(Z, 1, 2) @ R)
    L = np.tile(orto(S[:-1].mean(0)[None]), (n, 1, 1)) if ciclo else orto(suavizar(S, min(lento, n / 5)))
    D = S @ np.swapaxes(L, 1, 2)
    ang = np.arccos(np.clip((np.trace(D, axis1=1, axis2=2) - 1) / 2, -1, 1))
    v = np.stack([D[:, 2, 1] - D[:, 1, 2], D[:, 0, 2] - D[:, 2, 0], D[:, 1, 0] - D[:, 0, 1]], -1)
    fi = suavizar(unit(v + 1e-12) * np.minimum(ang, 1.6)[:, None], .6, ciclo)
    q = np.einsum('nji,nj->ni', Z, p)
    q = (q - (q[:-1].mean(0) if ciclo else suavizar(q, min(lento, n / 5)))) / comprimento * 2
    # sobe/desce e curva-se à frente -> dobra para cima e para baixo; torce, tomba e balança de lado -> dobra para os lados. Sempre CONTRA: é inércia
    sobe, lado = -(q[:, 2] * 1.4 + fi[:, 0]), -(fi[:, 2] + .7 * fi[:, 1] + q[:, 0])
    vivo = []
    for i, l in enumerate(lados):
        x = np.stack([sobe + .35 * l * lado, l * lado + .3 * sobe], -1) if i % 2 else np.stack([sobe - .2 * l * lado, l * lado + .55 * sobe], -1)
        forte = np.percentile(np.abs(x - x.mean(0)), 95, axis=0)
        x = (x - x.mean(0)) / np.maximum(forte, .012)                  # parado quase não há o que seguir: a vontade própria aparece mais
        meu = np.stack([deriva(n, 70 + 7 * i, ciclo, 34 + 5 * i), deriva(n, 71 + 7 * i, ciclo, 41 + 4 * i)], -1)
        vivo.append(suavizar((1 - vontade) * np.clip(x, -1.6, 1.6) + vontade * 1.3 * meu, .7, ciclo))
    t = np.arange(n)
    borda = np.ones(n) if ciclo else np.sin(np.pi / 2 * np.clip(t / min(4, n / 4), 0, 1)) ** 2 * np.sin(np.pi / 2 * np.clip((n - 1 - t) / min(5, n / 4), 0, 1)) ** 2
    return dict(giro=np.einsum('nij,nj->ni', Z, fi), vivo=vivo, borda=borda, carrega=carrega, chega=tuple(x * fps / 1000 for x in chega), postura=Z @ L)


def serpentear(E, W, cadeias, alvos=(), golpes=(), capsulas=(), ciclo=False, forca=1., semente=1, periodo=40, atraso=3.,
               arrasto=1.3, antecede=.8, vento=(0., 0., 0.), chao=.04, amplitude=(4, 11, 16, 21, 24, 27), enrola=(0, 0, 0, 10, 26, 44), frente=None,
               dobra_max=110, passo_max=(42, 27), corpo=None, abre=.5, nasce=None, *, diagnostico=None):
    """Tentáculo que muda de FORMA o tempo todo: dobra junta por junta, sem mola e sem esticar. Substitui `viver`+`simular`.

    diagnostico=[] recebe o erro final por cadeia com alvo. Só peso 1 exige contato.
    W já traz a cadeia na base que segue o corpo (o repouso girado junto). Para cada junta, da raiz à ponta:
      onda     dobra em dois eixos que chega `atraso` quadros depois na junta seguinte (serpenteia em espiral)
      arco     o arco do repouso abre e fecha, em vez de ser sempre o mesmo
      enrolar  a ponta fecha em caracol e desenrola, cada cadeia na sua fase
      arrasto  o giro e o deslocamento do corpo chegam `arrasto` quadros depois a cada junta
      alvo     alvos[i] = (T (n,3) no mundo, peso (n,) [, antecede]) ou None: a ponta vai a T com peso 1, fechando ou
               abrindo o arco (nunca esticando); a raiz se adianta `antecede` quadros por junta e a ponta chega na hora
               (segure a chave `antecede` x 5 quadros). antecede 0 = contato: a ponta está em T em todo quadro de peso 1
      golpe    golpes[i] = (arma, bate, solta, volta): a ponta enrola ao armar e passa do ponto depois de bater
    Voltas inteiras: todo clipe começa e acaba na mesma fase, então a onda nunca para e a emenda não salta.
    amplitude/enrola: graus por junta. capsulas: [(osso_a, osso_b, raio)] de que os pontos são empurrados para fora.
    frente: metros que a peça solta pode passar à frente da própria raiz (None = sem limite): sem isto a onda cobre o
    corpo e a cara na câmera do jogo. Com alvo (peso > 0) o limite se abre.
    corpo: o que `mando_do_corpo` devolve. Troca a onda própria (seno) pela história recente do corpo escrita ao longo da cadeia: cada junta leva
    `carrega` do giro do peito `chega` quadros depois, e dobra no ritmo do corpo. É assim que caudas, asas e cabelos da Riot se comportam (`./f estudo`).
    abre: quanto o arco do repouso abre e fecha com a onda (é o que mais muda a forma no meio da cadeia; na Riot quem muda é a ponta).
    nasce: por cadeia, (n,3) no mundo: para onde a BASE sai do corpo (força = comprimento). Manda na raiz e some até o meio. Só o vento, que puxa para trás, deitava a peça nas costas: lia como colada.
    dobra_max, passo_max: graus que uma junta pode dobrar e mudar por quadro (raiz, demais juntas). O jogo interpola cada junta: perto de 180°
    ela dava a volta pelo outro lado ENTRE dois quadros e a ponta estalava (140 cm no W), sem nenhuma foto mostrar.
    """
    n, W = len(W), W.copy()
    t = np.arange(n, dtype=float)
    vai = np.clip(t / 6, 0, 1)                      # no 1º quadro ninguém se adianta: a troca de clipe não salta
    for ic, c in enumerate(cadeias):
        o, k = c.ossos, len(c.ossos)
        P = np.vstack([E.bind[o, :3, 3], c.ponta])
        r = np.diff(P, axis=0)
        L = np.linalg.norm(r, axis=1)
        r = unit(r)
        e, th = np.zeros((k, 3)), np.zeros(k)
        for j in range(1, k):
            e[j] = unit(np.cross(r[j - 1], r[j]))
            th[j] = np.degrees(np.arccos(np.clip(r[j - 1] @ r[j], -1, 1)))
        plano = unit((e * th[:, None]).sum(0))     # junta reta não tem eixo próprio: dobra no plano do arco inteiro
        e[1:] = np.where(th[1:, None] < 1, plano, e[1:])
        a = unit(np.cross(P[-1] - P[0], (0, 0, 1.)))
        b = unit(np.cross(P[-1] - P[0], a))
        g = np.random.default_rng(semente * 100 + ic)
        fi = g.uniform(0, 2 * np.pi, 5)
        fi[0] = 2 * np.pi * (ic * .29 + .1)          # cada uma num ponto da onda: nunca as quatro juntas
        m = max(1, round((n - 1) / periodo))
        f0 = 2 * np.pi * m * t / max(1, n - 1)
        fl = min(.85, 2 * np.pi * atraso * m / max(1, n - 1))
        sentido = 1 if ic % 2 else -1
        al = alvos[ic] if ic < len(alvos) else None
        peso = al[1] if al is not None else np.zeros(n)
        gp = golpes[ic] if ic < len(golpes) else None

        fo = forca[ic] if np.ndim(forca) else forca
        vivo = None
        if corpo is not None:                                          # sinais do corpo lidos com atraso em cada junta; em ciclo e no começo valem zero no quadro 0: toda emenda casa
            v = corpo['vivo'][ic]
            vivo = [_no_tempo(v, t - atraso * j, ciclo) for j in range(k)]
            vivo = [x - x[0] for x in vivo] if ciclo else [x * corpo['borda'][:, None] for x in vivo]

        def dobras(lam, w):
            """Direções (n, k, 3) no referencial do repouso. lam: None = arco vivo; (n,) = arco pedido pelo alvo."""
            F, u = np.tile(np.eye(3), (n, 1, 1)), np.zeros((n, k, 3))
            calma = fo * (1 - .5 * w)
            for j in range(k):
                s = (j + 1) / k
                f = f0 - fl * j
                i = min(j, len(amplitude) - 1) if k == len(amplitude) else int(round(s * (len(amplitude) - 1)))
                if vivo is not None:
                    alfa, beta = amplitude[i] * calma * vivo[j][:, 0], sentido * .9 * amplitude[i] * calma * vivo[j][:, 1]
                    curl = enrola[i] * calma * np.clip(vivo[j][:, 0] * .5, -.35, 1)
                    onda_ = np.clip(vivo[j][:, 1], -1.2, 1.2)
                else:
                    alfa, beta, curl, onda_ = _onda_propria(j, i, f, f0, fl, fi, amplitude, enrola, calma, sentido)
                if gp is not None:
                    arma, bate, solta, volta = gp
                    x = [0, arma, bate, bate + 2.5, bate + 6, solta + 1, (solta + volta) / 2 + 1, volta]
                    x = np.maximum.accumulate(np.array(x, float) + np.arange(len(x)) * 1e-3)
                    y = [0, 1, 0, -.6, 0, 0, .5, 0]
                    curl = curl + 42 * s ** 1.4 * np.interp(t + 3. * (1 - s), x, y) * np.clip(t / 3, 0, 1) * np.clip((n - 1 - t) / 4, 0, 1)
                if j == 0:
                    B = rot(a, alfa) @ rot(b, beta)
                else:
                    arco = abre * fo * (1 - w) * onda_ if lam is None else lam - 1
                    if lam is None:
                        g_ = arco * th[j] + curl
                    else:                       # abaixo de 1 abre o arco do repouso; acima, enrola até fechar o círculo (alcança perto)
                        g_ = np.where(arco < 0, arco * th[j], arco * 40) + curl * .35
                    B = rot(e[j], g_) @ rot(a, alfa) @ rot(b, beta)
                F = F @ B
                u[:, j] = F @ r[j]
            return u

        D = orto(W[:, o[0]] @ E.inv[o[0]])
        p0 = W[:, o[0], :3, 3]
        livre = np.einsum('nij,nkj->nki', D, dobras(None, peso))        # sem alvo
        for j in range(k):
            Dj = orto(_no_tempo(D, t - arrasto * j, ciclo))             # o giro do corpo chega atrasado à ponta
            d = np.einsum('nij,nj->ni', Dj @ np.swapaxes(D, 1, 2), livre[:, j])
            if corpo is not None:
                s_ = j / max(1, k - 1)
                v = _no_tempo(corpo['giro'], t - corpo['chega'][0] - (corpo['chega'][1] - corpo['chega'][0]) * s_, ciclo) * (corpo['carrega'][0] + (corpo['carrega'][1] - corpo['carrega'][0]) * s_)
                a_ = np.linalg.norm(v, axis=1)
                d = np.einsum('nij,nj->ni', rot(unit(v + [0, 0, 1e-9]), np.degrees(a_)), d)
            puxa = (p0 - _no_tempo(p0, t - arrasto * j - 1, ciclo)) / L[j] * .5
            puxa *= np.minimum(1, .7 / np.maximum(1e-9, np.linalg.norm(puxa, axis=1, keepdims=True)))
            sai = 0 if nasce is None or nasce[ic] is None else nasce[ic] * max(0., 1 - j / (.95 * k)) ** 1.3
            livre[:, j] = unit(d - puxa + sai + np.asarray(vento, float) * ((j + 1) / k))
        d = unit(suavizar(livre, .5, ciclo))                           # antes da mira: suavizar depois desviava a ponta do alvo
        if al is not None and peso.max() > 0:
            T, lead = al[0], al[2] if len(al) > 2 else antecede
            grade = np.linspace(0, 2.4, 20)
            corda = np.stack([np.linalg.norm((dobras(np.full(n, q), peso) * L[None, :, None]).sum(1), axis=-1) for q in grade])
            corda = np.minimum.accumulate(corda, axis=0)                # mais arco nunca alcança mais longe
            d = d.copy()
            for j in range(k):
                q = t + lead * (k - 1 - j) * vai
                wj = np.clip(_no_tempo(peso, q, ciclo), 0, 1)
                Tj = _no_tempo(T, q, ciclo)
                dist = np.linalg.norm(Tj - p0, axis=1)
                lam = np.array([np.interp(dist[i], corda[::-1, i], grade[::-1]) for i in range(n)])
                u = np.einsum('nij,nkj->nki', D, dobras(lam, peso))
                G = giro_entre((u * L[None, :, None]).sum(1), Tj - p0)
                mira = np.einsum('nij,nj->ni', G, u[:, j])
                eixo = np.cross(d[:, j], mira)
                ang = np.arccos(np.clip((d[:, j] * mira).sum(-1), -1, 1))
                eixo = np.where(np.linalg.norm(eixo, axis=1, keepdims=True) < 1e-6, np.array([1., 0, 0]), eixo)
                d[:, j] = np.einsum('nij,nj->ni', rot(unit(eixo), np.degrees(ang) * wj), d[:, j])
        caps = [(W[:, i, :3, 3], W[:, i2, :3, 3], raio) for i, i2, raio in capsulas]

        def passo(d):
            """Anda a cadeia da raiz à ponta: tira de dentro do corpo e do chão mantendo o comprimento."""
            p = np.zeros((n, k + 1, 3))
            p[:, 0] = p0
            for j in range(k):
                q = p[:, j] + d[:, j] * L[j]
                if j:
                    for x, y, raio in caps:
                        ab = y - x
                        h = x + np.clip(((q - x) * ab).sum(1) / np.maximum(1e-9, (ab * ab).sum(1)), 0, 1)[:, None] * ab
                        v = q - h
                        l = np.linalg.norm(v, axis=1, keepdims=True)
                        q = np.where(l < raio + .05, h + v / np.maximum(l, 1e-6) * (raio + .05), q)
                        meio = (p[:, j] + q) / 2            # o meio do gomo também não atravessa (os gomos são longos)
                        h = x + np.clip(((meio - x) * ab).sum(1) / np.maximum(1e-9, (ab * ab).sum(1)), 0, 1)[:, None] * ab
                        v = meio - h
                        l = np.linalg.norm(v, axis=1, keepdims=True)
                        q = np.where(l < raio + .03, q + 2 * v / np.maximum(l, 1e-6) * (raio + .03 - l), q)
                if frente is not None:
                    costas = D[:, :, 1]                             # o +Y do repouso, girado com o corpo
                    passa = np.minimum(0, ((q - p0) * costas).sum(1) + frente + 4 * peso)
                    q = q - costas * (.85 * passa)[:, None]
                if chao is not None:                        # com a raiz enterrada (o corpo sumiu no chão) não há chão que segure
                    q[:, 2] = np.where(p0[:, 2] > .2, np.maximum(q[:, 2], chao), q[:, 2])
                p[:, j + 1] = p[:, j] + unit(q - p[:, j]) * L[j]
            return p
        empurrao = np.diff(passo(d), axis=1) / L[None, :, None] - d
        p = passo(unit(d + suavizar(empurrao, .8, ciclo)))             # a colisão empurra aos saltos: só a correção é suavizada
        lim = [dobra_max if j else dobra_max * 1.4 for j in range(k)]
        G, loc = D, []
        for j in range(k):
            loc.append(_corta(np.einsum('nji,nj->ni', G, unit(p[:, j + 1] - p[:, j])), r[j], lim[j]))
            G = G @ giro_entre(r[j], loc[j])

        def anda(loc):
            Gs, qs = [D], [p0]
            for j in range(k):
                Gs.append(Gs[j] @ giro_entre(r[j], loc[j]))
                qs.append(qs[j] + np.einsum('nij,j->ni', Gs[j + 1], r[j]) * L[j])
            return Gs, qs
        meta, com = p[:, -1], np.flatnonzero(peso > 0)
        tentativas = 0
        if len(com):                                                   # junta que bateu no limite tirou a ponta do alvo: as outras dividem o que falta
            for _ in range(40):
                if np.linalg.norm(anda(loc)[1][-1] - meta, axis=1)[com].max() < .008:
                    break
                tentativas += 1
                for j in range(k - 1, -1, -1):
                    Gs, qs = anda(loc)
                    falta = giro_entre(qs[-1] - qs[j], meta - qs[j])
                    novo = np.einsum('nji,nj->ni', Gs[j], np.einsum('nij,nj->ni', falta, np.einsum('nij,j->ni', Gs[j + 1], r[j])))
                    w = (.6 * np.clip(peso, 0, 1))[:, None]
                    loc[j] = _corta(unit(loc[j] * (1 - w) + novo * w), r[j], lim[j])
        loc = [_junta_viva(loc[j], r[j], lim[j], passo_max[j > 0], ciclo) for j in range(k)]
        Gs, qs = anda(loc)
        if diagnostico is not None and al is not None:
            alvo = np.asarray(al[0])[com]
            final = qs[-1][com]
            erro = np.linalg.norm(final - alvo, axis=1)
            contato = peso[com] >= 1.
            longe = np.linalg.norm(alvo - p0[com], axis=1) > L.sum() + 1e-9
            if not contato.any():
                parada = 'sem_contato_exigido'
            elif (longe & contato).any():
                parada = 'fora_do_alcance'
            elif np.all(erro[contato] <= .008):
                parada = 'meta'
            else:
                parada = 'esgotado' if tentativas == 40 else 'residuo_apos_limites'
            diagnostico.append(dict(cadeia=ic, quadros=com.tolist(), peso=peso[com].tolist(),
                                    meta_m=alvo.tolist(), final_m=final.tolist(), residuo_m=erro.tolist(),
                                    alcance_m=float(L.sum()), tolerancia_m=.008, fora_do_alcance=com[longe].tolist(),
                                    dobra_graus=lim, passo_graus=list(passo_max), iteracoes=tentativas,
                                    max_iteracoes=40, parada=parada))
        for j, osso in enumerate(o):
            W[:, osso, :3, :3] = Gs[j + 1] @ E.bind[osso][:3, :3]
            W[:, osso, :3, 3] = qs[j]
    return W


def puxar(E, W, cadeias, ref, u):
    """Leva as cadeias de W para a forma que têm em `ref` (n, J, 4, 4, mesmo quadro a quadro) com peso u (n,).

    Serve para um clipe que acaba em outro (parar de agir e correr): as direções de cada segmento se misturam a partir
    da raiz de W, então nada estica e a raiz continua no corpo.
    """
    W, u = W.copy(), np.asarray(u, float)
    for c in cadeias:
        o = c.ossos
        fim = lambda M: (M[:, o[-1]] @ E.inv[o[-1]] @ np.r_[c.ponta, 1])[:, :3]
        X, Y = (np.concatenate([M[:, o][:, :, :3, 3], fim(M)[:, None]], 1) for M in (W, ref))
        L = np.linalg.norm(np.diff(X, axis=1), axis=-1)
        p = X[:, 0]
        for j, osso in enumerate(o):
            a, b = unit(X[:, j + 1] - X[:, j]), unit(Y[:, j + 1] - Y[:, j])
            eixo = np.cross(a, b)
            eixo = np.where(np.linalg.norm(eixo, axis=1, keepdims=True) < 1e-6, np.array([1., 0, 0]), eixo)
            d = np.einsum('nij,nj->ni', rot(unit(eixo), np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1))) * u), a)
            gira = giro_entre(a, d)
            W[:, osso, :3, :3] = gira @ W[:, osso, :3, :3]
            W[:, osso, :3, 3] = p
            p = p + d * L[:, j:j + 1]
    return W


def linha(E, W, c, m=28):
    """Linha central de uma cadeia já posada. -> (juntas (n,k+1,3), pontos (n,m,3), escala (n,), fração de cada junta, fração de cada ponto)"""
    o = list(c.ossos)
    J = np.concatenate([W[:, o][:, :, :3, 3], (W[:, o[-1]] @ E.inv[o[-1]] @ np.r_[c.ponta, 1])[:, None, :3]], 1)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([E.bind[o, :3, 3], c.ponta]), axis=0), axis=1))]
    s, u = s / s[-1], np.linspace(0, 1, m)
    k = np.linalg.norm(W[:, o[0], :3, 0], axis=1) / np.linalg.norm(E.bind[o[0], :3, 0])
    return J, _pontos(J, s, u), k, s, u


def _pontos(J, s, u):
    i = np.clip(np.searchsorted(s, u, 'right') - 1, 0, len(s) - 2)
    t = ((u - s[i]) / (s[i + 1] - s[i]))[None, :, None]
    return J[:, i] * (1 - t) + J[:, i + 1] * t


def cruzamento(E, W, cadeias, grossura):
    """Quanto as cadeias se atravessam em cada quadro (m, > 0 = uma dentro da outra). grossura: (posições 0..1, raios). A raiz (primeiros 8 %) não conta: ali elas nascem juntas."""
    Q = [linha(E, W, c) for c in cadeias]
    r = np.full(len(W), -1.)
    for a in range(len(Q)):
        for b in range(a + 1, len(Q)):
            (_, X, ka, _, u), (_, Y, kb, _, _) = Q[a], Q[b]
            q = np.interp(u, *grossura)
            d = q[None, :, None] * ka[:, None, None] + q[None, None] * kb[:, None, None] - np.linalg.norm(X[:, :, None] - Y[:, None], axis=-1)
            r = np.maximum(r, d[:, u > .08][:, :, u > .08].max((1, 2)))
    return r


def separar(E, W, cadeias, grossura, capsulas=(), firmes=None, ciclo=False, folga=.025, voltas=60, chao=.03, peito=None):
    """Nenhum apêndice atravessa outro, nem o corpo. Empurra os trechos que se cruzam, passa o empurrão às juntas, alisa no tempo e refaz a cadeia da raiz com o mesmo comprimento.

    firmes: por cadeia (n,), 0 a 1: quanto ela está ocupada (cravada, batendo); quem está ocupado não cede, o outro é que sai do caminho.
    O lado para onde cada um sai é sempre o da própria raiz: quando as linhas se cruzam, "o lado mais perto" troca de um quadro para o outro e a peça estala.
    capsulas: [(osso_a, osso_b, raio)] do corpo. peito: osso cuja direção dá o que é cima e lado.
    """
    n, W = len(W), W.copy()
    Q = [linha(E, W, c) for c in cadeias]
    J, esc, S, u = [q[0].copy() for q in Q], [q[2] for q in Q], [q[3] for q in Q], Q[0][4]
    J0 = [j.copy() for j in J]
    firmes = firmes or [np.zeros(n) for _ in cadeias]
    q = np.interp(u, *grossura)
    chapeu = [np.clip(1 - np.abs(u[:, None] - s[None]) / np.gradient(s)[None], 0, 1) for s in S]                      # (pontos, juntas)
    raiz = [E.bind[c.ossos[1], :3, 3] for c in cadeias]
    R = orto(W[:, peito] @ E.inv[peito]) if peito is not None else np.tile(np.eye(3), (n, 1, 1))
    Rc = [(W[:, a, :3, 3], W[:, b, :3, 3], r) for a, b, r in capsulas]
    conta = (u > .08).astype(float)
    for volta in range(voltas):
        X = [_pontos(j, s, u) for j, s in zip(J, S)]
        F = [np.zeros((n, len(u), 3)) for _ in J]
        pior = 0.
        for a in range(len(J)):
            for b in range(a + 1, len(J)):
                d = X[a][:, :, None] - X[b][:, None]
                l = np.linalg.norm(d, axis=-1)
                falta = (q[None, :, None] * esc[a][:, None, None] + q[None, None] * esc[b][:, None, None] + folga - l) * conta[None, :, None] * conta[None, None]
                if falta.max() <= 0:
                    continue
                pior = max(pior, float(falta.max()))
                lado = np.einsum('nij,j->ni', R, unit(raiz[a] - raiz[b]))
                dire = unit(d / np.maximum(l, 1e-6)[..., None] * np.clip(l / .12, 0, 1)[..., None] + lado[:, None, None] * 1.1)
                wa = .5 + .45 * (firmes[b] - firmes[a])
                for k, eixo, sinal, w in ((a, 2, 1, wa), (b, 1, -1, 1 - wa)):
                    i = falta.argmax(eixo)
                    f = np.take_along_axis(falta, np.expand_dims(i, eixo), eixo).squeeze(eixo).clip(0)
                    v = np.take_along_axis(dire, np.expand_dims(i, eixo)[..., None], eixo).squeeze(eixo)
                    F[k] += sinal * v * (f * w[:, None])[..., None]
        for a in range(len(J)):
            for A, B, r in Rc:
                ab = (B - A)[:, None]
                h = A[:, None] + np.clip(((X[a] - A[:, None]) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9), 0, 1)[..., None] * ab
                v = X[a] - h
                l = np.linalg.norm(v, axis=-1)
                falta = (r + q[None] * esc[a][:, None] - l) * (u > .16)[None]
                F[a] += (v / np.maximum(l, 1e-6)[..., None]) * (falta.clip(0) * .6)[..., None]
        if pior <= folga * .3 and volta:
            break
        for a in range(len(J)):
            peso = (np.abs(F[a]).sum(-1) > 0).astype(float)
            d = np.einsum('npk,pj->njk', F[a], chapeu[a]) / np.maximum(np.einsum('np,pj->nj', peso, chapeu[a]), .5)[..., None]
            d[:, 0] = 0
            d = suavizar(d, 1.2, ciclo) * 1.15                            # entra e sai em alguns quadros: desvio que liga e desliga é tranco
            p = J[a] + d
            if chao is not None:
                p[:, 1:, 2] = np.where(J0[a][:, 1:, 2] > 0, np.maximum(p[:, 1:, 2], np.minimum(chao, J0[a][:, 1:, 2])), p[:, 1:, 2])
            L = np.linalg.norm(np.diff(J0[a], axis=1), axis=-1)
            for j in range(p.shape[1] - 1):
                novo = p[:, j] + unit(p[:, j + 1] - p[:, j]) * L[:, j:j + 1]
                p[:, j + 2:] += (novo - p[:, j + 1])[:, None]
                p[:, j + 1] = novo
            J[a] = p
    for c, j, j0 in zip(cadeias, J, J0):
        for i, osso in enumerate(c.ossos):
            G = giro_entre(unit(j0[:, i + 1] - j0[:, i]), unit(j[:, i + 1] - j[:, i]))
            W[:, osso, :3, :3] = G @ W[:, osso, :3, :3]
            W[:, osso, :3, 3] = j[:, i]
    return W


def medir_forma(X, raiz=None, max_atraso=15, quadros=60):
    """Régua de corpo mole (tentáculo, cauda, língua): quanto a FORMA muda, não quanto a peça se desloca.

    X: (n quadros, k+1 pontos raiz->ponta). raiz: (n, 3, 3) giro do corpo que segura a cadeia, para não contar o giro dele.
    A dobra de cada junta interna é um vetor (2 eixos) num referencial transportado ao longo da própria cadeia: não muda
    se a peça girar ou andar inteira. Devolve:
      dobra      graus médios de dobra por junta (a curvatura)
      amplitude  quanto a dobra de cada junta varia (2x o p95 do desvio da média, graus)
      troca      graus por quadro que a dobra muda (p50)
      atraso     quadros entre uma junta e a seguinte (>0 = a onda vai da raiz à ponta) e a correlação desse ajuste
      forma      % do comprimento: distância média entre a forma de cada quadro e a mais diferente dela, já alinhadas
    """
    X = np.asarray(X, float)
    n, k = len(X), X.shape[1] - 1
    if raiz is not None:
        X = np.einsum('nji,nkj->nki', raiz, X - X[:, :1])
    d = unit(np.diff(X, axis=1))
    ref = np.tile([1., 0, 0], (n, 1)) if abs(d[:, 0, 0].mean()) < .9 else np.tile([0, 1., 0], (n, 1))
    ref = unit(ref - d[:, 0] * (ref * d[:, 0]).sum(-1, keepdims=True))
    K = np.zeros((n, k - 1, 2))
    for j in range(1, k):
        a, b = d[:, j - 1], d[:, j]
        v, c = np.cross(a, b), (a * b).sum(-1, keepdims=True)
        ang = np.arccos(np.clip(c, -1, 1))
        eixo = v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
        K[:, j - 1] = np.degrees(ang) * np.c_[(eixo * ref).sum(-1), (eixo * np.cross(a, ref)).sum(-1)]
        G = giro_entre(a, b)                                    # o referencial segue a cadeia sem torcer
        ref = np.einsum('nij,nj->ni', G, ref)
    D = K - K.mean(0)
    amp = 2 * np.percentile(np.linalg.norm(D, axis=-1), 95, axis=0)
    troca = np.percentile(np.linalg.norm(np.diff(K, axis=0), axis=-1), 50, axis=0) if n > 1 else 0 * amp
    atraso, corr = [], []
    m = min(max_atraso, n // 3)
    lags = []
    for q in range(-m, m + 1):                                  # todas as juntas de uma vez
        a, b = D[max(0, -q):n - max(0, q), :-1], D[max(0, q):n - max(0, -q), 1:]
        lags.append((a * b).sum((0, 2)) / np.maximum(1e-9, np.sqrt((a * a).sum((0, 2)) * (b * b).sum((0, 2)))))
    for j in range(k - 2):
        r = [x[j] for x in lags]
        i = int(np.argmax(r))
        fino = 0.
        if 0 < i < len(r) - 1 and (den := r[i - 1] - 2 * r[i] + r[i + 1]) < 0:
            fino = .5 * (r[i - 1] - r[i + 1]) / den
        atraso.append(i - m + fino)
        corr.append(r[i])
    # forma no referencial de cada quadro: melhor rotação (Kabsch) entre pares de quadros
    Y = X - X.mean(1, keepdims=True)
    q = np.unique(np.linspace(0, n - 1, min(n, quadros)).astype(int)) if quadros < 60 else np.arange(0, n, max(1, n // 60))
    u, _, v = np.linalg.svd(np.einsum('aki,bkj->abij', Y[q], Y[q]))
    u[..., :, 2] *= np.sign(np.linalg.det(u @ v))[..., None]
    dif = np.linalg.norm(np.einsum('aki,abij->abkj', Y[q], u @ v) - Y[q][None], axis=-1).mean(-1)
    comp = np.linalg.norm(np.diff(X, axis=1), axis=-1).sum(1).mean()
    return dict(dobra=np.linalg.norm(K, axis=-1).mean(0), amplitude=amp, troca=np.asarray(troca), atraso=np.array(atraso), corr=np.array(corr),
                forma=float(100 * dif.max(1).mean() / comp), comprimento=float(comp))


def resumo_forma(r):
    """Uma linha com o que importa de `medir_forma`."""
    bom = r['corr'] > .4
    a = float(np.median(r['atraso'][bom])) if bom.any() else float('nan')
    return (f"dobra {r['dobra'].mean():5.1f}° varia {r['amplitude'].mean():5.1f}° (raiz {r['amplitude'][0]:4.0f} ponta {r['amplitude'][-1]:4.0f}) "
            f"{r['troca'].mean():4.1f}°/q  atraso {a:+5.1f} q/junta  forma {r['forma']:4.1f}%")
